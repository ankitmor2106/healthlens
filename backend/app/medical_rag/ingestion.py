"""Knowledge ingestion pipeline: registry → fetch (or snapshot) → clean → chunk → embed →
staging → automated provenance review → publish → archive superseded. Idempotent."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.clinical_engine.catalog import get_catalog
from app.core.config import get_settings
from app.core.db import service_session
from app.core.logging import get_logger
from app.medical_rag.connectors.base import FetchedDocument, PoliteFetcher
from app.medical_rag.connectors.sources_impl import CONNECTORS
from app.medical_rag.models import get_embedder
from app.medical_rag.sources import load_registry
from app.medical_rag.store import (
    archive_missing,
    automated_provenance_review,
    ensure_vector_index,
    now,
    publish,
    sync_sources,
    upsert_document,
)
from app.medical_rag.text import chunk_document, document_hash
from app.models.tables import KnowledgeIngestionJob

log = get_logger(__name__)


@dataclass(slots=True)
class IngestionReport:
    job_id: str
    source_id: str
    mode: str
    documents_seen: int = 0
    new: int = 0
    new_versions: int = 0
    unchanged: int = 0
    published: int = 0
    rejected: int = 0
    archived: int = 0
    chunks: int = 0
    embeddings_added: int = 0
    errors: list[str] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__slots__}  # type: ignore[attr-defined]


def snapshot_dir() -> Path:
    return get_settings().kb_path("seed_data/snapshots")


def save_snapshot(doc: FetchedDocument) -> None:
    d = snapshot_dir() / doc.source_id
    d.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid5(uuid.NAMESPACE_URL, doc.external_id).hex + ".json"
    (d / name).write_text(json.dumps(doc.to_snapshot(), indent=2, ensure_ascii=False), encoding="utf-8")


def load_snapshots(source_id: str) -> list[FetchedDocument]:
    d = snapshot_dir() / source_id
    if not d.exists():
        return []
    return [FetchedDocument.from_snapshot(json.loads(p.read_text(encoding="utf-8"))) for p in sorted(d.glob("*.json"))]


def ingest_source(
    source_id: str,
    *,
    from_snapshot: bool = False,
    write_snapshot: bool = False,
    auto_publish: bool = True,
    trigger: str = "cli",
    mode: str = "ingest",
) -> IngestionReport:
    settings = get_settings()
    registry = load_registry()
    spec = registry.sources.get(source_id)
    if spec is None:
        raise ValueError(f"unknown source {source_id}")
    if not spec.enabled:
        raise PermissionError(f"source {source_id} is not enabled in the registry: {spec.blocked_reason or 'disabled'}")
    catalog = get_catalog()
    embedder = get_embedder()
    allowed = {"clinician_approved"} | ({"source_verified"} if settings.knowledge_allow_source_verified else set())

    with service_session() as s:
        sync_sources(s, registry)
        job = KnowledgeIngestionJob(source_id=source_id, trigger=trigger, mode=mode, status="running")
        s.add(job)
        s.flush()
        job_id = job.id
    report = IngestionReport(job_id=str(job_id), source_id=source_id, mode=mode)

    if from_snapshot:
        docs_iter = iter(load_snapshots(source_id))
    else:
        connector = CONNECTORS.get(source_id)
        if connector is None:
            raise ValueError(f"no connector for {source_id}")
        fetcher = PoliteFetcher(int(spec.config.get("requests_per_minute", 20)))
        docs_iter = connector(spec, catalog, fetcher)

    seen: set[str] = set()
    status = "failed"
    try:
        for doc in docs_iter:
            report.documents_seen += 1
            seen.add(doc.external_id)
            if write_snapshot:
                save_snapshot(doc)
            chunks = chunk_document(doc, catalog, settings.rag_chunk_tokens, settings.rag_chunk_overlap_tokens)
            if not chunks:
                report.errors.append(f"no content: {doc.url}")
                continue
            content_hash = document_hash(doc)
            with service_session() as s:
                ensure_vector_index(s, embedder.model_name, embedder.dimensions)
                outcome = upsert_document(s, doc, spec, content_hash, chunks, embedder, job_id)
                report.chunks += outcome.chunks
                report.embeddings_added += outcome.embeddings_added
                if outcome.action == "unchanged":
                    report.unchanged += 1
                else:
                    report.new += outcome.action == "new"
                    report.new_versions += outcome.action == "new_version"
                    if automated_provenance_review(s, outcome.document_id, spec):
                        if auto_publish and publish(s, outcome.document_id, allowed):
                            report.published += 1
                    else:
                        report.rejected += 1
                report.documents.append(
                    {
                        "title": doc.title,
                        "url": doc.url,
                        "action": outcome.action,
                        "chunks": outcome.chunks,
                        "tests": doc.associated_tests,
                        "last_reviewed": doc.last_reviewed_date.isoformat() if doc.last_reviewed_date else None,
                    }
                )
        if mode in ("update_check", "ingest") and not from_snapshot and report.documents_seen:
            with service_session() as s:
                report.archived = archive_missing(s, source_id, seen)
        status = "completed" if not report.errors else "partial"
    except Exception as exc:
        report.errors.append(f"{type(exc).__name__}: {str(exc)[:200]}")
        status = "failed"
        raise
    finally:
        with service_session() as s:
            job_row = s.get(KnowledgeIngestionJob, job_id)
            if job_row is not None:
                job_row.status = status
                job_row.finished_at = now()
                job_row.stats = {k: v for k, v in report.as_dict().items() if k != "documents"}
                job_row.review_report = {
                    "documents": report.documents[:500],
                    "allowed_review_statuses": sorted(allowed),
                    "note": "Automated provenance review only; no clinical review performed.",
                }
                job_row.error_message = "; ".join(report.errors)[:1000] or None
    log.info("ingestion finished", fields={k: v for k, v in report.as_dict().items() if k not in ("documents", "errors")})
    return report


def ingest_all(from_snapshot: bool = False, write_snapshot: bool = False, trigger: str = "cli") -> list[IngestionReport]:
    reports = []
    local_sources = {"indian_official_guidelines", "local_reviewed_documents"}
    for spec in load_registry().enabled():
        if spec.id not in CONNECTORS:
            continue
        if from_snapshot and not load_snapshots(spec.id) and spec.id not in local_sources:
            log.warning("no snapshots for source", fields={"source": spec.id})
            continue
        reports.append(
            ingest_source(
                spec.id,
                from_snapshot=from_snapshot and spec.id not in local_sources,
                write_snapshot=write_snapshot,
                trigger=trigger,
            )
        )
    return reports
