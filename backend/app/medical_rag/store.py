"""Persistence for the knowledge base: sources, versioned documents, chunks, embeddings,
review records and publication (idempotent)."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.medical_rag.connectors.base import FetchedDocument
from app.medical_rag.models import Embedder
from app.medical_rag.sources import Registry, SourceSpec
from app.medical_rag.text import Chunk
from app.models.tables import (
    KnowledgeReviewRecord,
    MedicalDocument,
    MedicalDocumentChunk,
    MedicalEmbedding,
    MedicalSource,
)


@dataclass(slots=True)
class UpsertOutcome:
    document_id: uuid.UUID
    action: str  # new | unchanged | new_version
    chunks: int
    embeddings_added: int


def sync_sources(session: Session, registry: Registry) -> None:
    for spec in registry.sources.values():
        row = session.get(MedicalSource, spec.id)
        values = dict(
            name=spec.name,
            organization=spec.organization,
            base_url=spec.base_url,
            source_type=spec.source_type,
            license=spec.license,
            reuse_terms=spec.reuse_terms,
            authority_tier=spec.authority_tier,
            evidence_category=spec.evidence_category,
            jurisdiction=spec.jurisdiction,
            enabled=spec.enabled,
            registry_version=registry.version,
            config=spec.config,
        )
        if row is None:
            session.add(MedicalSource(id=spec.id, **values))
        else:
            for k, v in values.items():
                setattr(row, k, v)
    session.flush()


def ensure_vector_index(session: Session, model_name: str, dims: int) -> None:
    """Per-model HNSW expression index (pgvector supports indexing typmod-cast expressions)."""
    suffix = hashlib.sha1(model_name.encode(), usedforsecurity=False).hexdigest()[:10]
    name = f"medical_embeddings_hnsw_{suffix}"
    safe_model = model_name.replace("'", "''")
    session.execute(
        text(
            f"create index if not exists {name} on public.medical_embeddings "
            f"using hnsw ((embedding::vector({int(dims)})) vector_cosine_ops) where model_name = '{safe_model}'"
        )
    )


def _embed_missing(session: Session, doc_id: uuid.UUID, title: str, chunks: list[MedicalDocumentChunk], embedder: Embedder) -> int:
    existing = set(
        session.execute(
            select(MedicalEmbedding.chunk_id).where(
                MedicalEmbedding.chunk_id.in_([c.id for c in chunks]), MedicalEmbedding.model_name == embedder.model_name
            )
        ).scalars()
    )
    todo = [c for c in chunks if c.id not in existing]
    if not todo:
        return 0
    texts = [(f"{title} — {c.section_heading}\n{c.content}" if c.section_heading else f"{title}\n{c.content}") for c in todo]
    vectors = embedder.embed_documents(texts)
    for c, vec in zip(todo, vectors, strict=True):
        session.add(
            MedicalEmbedding(
                chunk_id=c.id,
                model_name=embedder.model_name,
                model_version=embedder.model_version,
                dimensions=embedder.dimensions,
                embedding=vec.tolist(),
            )
        )
    return len(todo)


def upsert_document(
    session: Session,
    doc: FetchedDocument,
    spec: SourceSpec,
    content_hash: str,
    chunks: list[Chunk],
    embedder: Embedder,
    job_id: uuid.UUID | None,
) -> UpsertOutcome:
    active = session.execute(
        select(MedicalDocument).where(
            MedicalDocument.source_id == spec.id,
            MedicalDocument.external_id == doc.external_id,
            MedicalDocument.status == "active",
        )
    ).scalar_one_or_none()
    same = session.execute(
        select(MedicalDocument).where(
            MedicalDocument.source_id == spec.id,
            MedicalDocument.external_id == doc.external_id,
            MedicalDocument.content_hash == content_hash,
        )
    ).scalar_one_or_none()
    if same is not None:
        rows = list(session.execute(select(MedicalDocumentChunk).where(MedicalDocumentChunk.document_id == same.id)).scalars())
        added = _embed_missing(session, same.id, same.title, rows, embedder)
        return UpsertOutcome(same.id, "unchanged", len(rows), added)

    version = 1
    if active is not None:
        version = active.version + 1
    population = doc.raw_metadata.get("population") or spec.population
    new_doc = MedicalDocument(
        source_id=spec.id,
        external_id=doc.external_id,
        title=doc.title[:300],
        source_url=doc.url,
        publication_date=doc.publication_date,
        last_reviewed_date=doc.last_reviewed_date,
        guideline_version=doc.raw_metadata.get("guideline_version"),
        specialty=doc.raw_metadata.get("specialty"),
        associated_tests=doc.associated_tests,
        population=population,
        jurisdiction=spec.jurisdiction,
        evidence_category=doc.raw_metadata.get("evidence_category") or spec.evidence_category,
        authority_tier=int(doc.raw_metadata.get("authority_tier") or spec.authority_tier),
        license=doc.raw_metadata.get("license") or spec.license,
        review_status="staged",
        status="staged",
        content_hash=content_hash,
        version=version,
        supersedes_id=active.id if active else None,
        language=doc.language,
        retrieved_at=doc.retrieved_at,
        ingestion_job_id=job_id,
        raw_metadata={k: v for k, v in doc.raw_metadata.items() if isinstance(v, str | int | float | list | bool | type(None))},
    )
    session.add(new_doc)
    session.flush()
    rows = []
    for ch in chunks:
        row = MedicalDocumentChunk(
            document_id=new_doc.id,
            chunk_index=ch.index,
            section_heading=(ch.heading or None),
            content=ch.content,
            token_count=ch.token_count,
            associated_tests=ch.associated_tests,
            content_hash=ch.content_hash,
        )
        session.add(row)
        rows.append(row)
    session.flush()
    added = _embed_missing(session, new_doc.id, new_doc.title, rows, embedder)
    return UpsertOutcome(new_doc.id, "new_version" if active else "new", len(rows), added)


def automated_provenance_review(session: Session, document_id: uuid.UUID, spec: SourceSpec) -> bool:
    """Automated check that the document comes from an enabled, licensed registry source.

    This is NOT clinical review: it marks the document `source_verified`, never
    `clinician_approved`."""
    doc = session.get(MedicalDocument, document_id)
    if doc is None or doc.review_status != "staged":
        return False
    problems = []
    if not spec.enabled:
        problems.append("source disabled")
    if not doc.license:
        problems.append("missing licence")
    prefixes = spec.config.get("allowed_url_prefixes")
    if prefixes and not any(doc.source_url.startswith(p) for p in prefixes):
        problems.append("URL outside approved prefixes")
    decision = "approved" if not problems else "rejected"
    session.add(
        KnowledgeReviewRecord(
            document_id=document_id,
            reviewer_label="automated-provenance-check",
            review_type="automated_provenance",
            decision=decision,
            notes="; ".join(problems) or "registry source, licence and URL verified; not a clinical review",
        )
    )
    doc.review_status = "source_verified" if decision == "approved" else "rejected"
    return decision == "approved"


def publish(session: Session, document_id: uuid.UUID, allowed_review_statuses: set[str]) -> bool:
    doc = session.get(MedicalDocument, document_id)
    if doc is None or doc.review_status not in allowed_review_statuses or doc.status == "active":
        return False
    session.execute(
        update(MedicalDocument)
        .where(
            MedicalDocument.source_id == doc.source_id,
            MedicalDocument.external_id == doc.external_id,
            MedicalDocument.status == "active",
            MedicalDocument.id != doc.id,
        )
        .values(status="archived")
    )
    session.flush()
    doc.status = "active"
    return True


def archive_missing(session: Session, source_id: str, seen_external_ids: set[str]) -> int:
    """Archive active documents of a source that are no longer present upstream."""
    res = session.execute(
        update(MedicalDocument)
        .where(
            MedicalDocument.source_id == source_id,
            MedicalDocument.status == "active",
            MedicalDocument.external_id.not_in(seen_external_ids or {"__none__"}),
        )
        .values(status="archived")
    )
    return res.rowcount or 0


def knowledge_version(session: Session) -> str:
    row = session.execute(
        select(func.count(MedicalDocument.id), func.max(MedicalDocument.ingested_at)).where(MedicalDocument.status == "active")
    ).one()
    count, latest = row
    stamp = latest.astimezone(UTC).strftime("%Y%m%dT%H%M%S") if latest else "empty"
    return f"kb-{count}-{stamp}"


def now() -> datetime:
    return datetime.now(UTC)
