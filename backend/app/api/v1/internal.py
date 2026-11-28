"""Authenticated internal endpoints for n8n orchestration.

n8n passes only opaque job / source identifiers; all medical content stays inside the backend.
Responses never include medical content.
"""

from __future__ import annotations

import threading
import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.core.db import service_session
from app.core.errors import NotFoundError, PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger, redact_string
from app.medical_rag.ingestion import ingest_source
from app.medical_rag.sources import load_registry
from app.models.tables import ReportAnalysisJob
from app.schemas.api import InternalErrorReport, InternalFailRequest, InternalIngestRequest
from app.security.internal import require_internal
from app.services import audit
from app.services.pipeline import STAGES, fail_job, run_stage

log = get_logger(__name__)
router = APIRouter(prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal)])

TRANSIENT_HINTS = ("timeout", "timed out", "econnreset", "econnrefused", "503", "502", "504", "429", "rate limit", "socket hang up")


@router.get("/jobs/{job_id}")
def job_status(job_id: uuid.UUID) -> dict[str, Any]:
    with service_session() as s:
        job = s.get(ReportAnalysisJob, job_id)
        if job is None:
            raise NotFoundError("Job not found.")
        return {
            "job_id": str(job.id),
            "status": job.status,
            "current_stage": job.current_stage,
            "attempt": job.attempt,
            "orchestrator": job.orchestrator,
            "stages": STAGES,
        }


@router.post("/jobs/{job_id}/stages/{stage}")
def run_job_stage(job_id: uuid.UUID, stage: str) -> dict[str, Any]:
    if stage not in STAGES:
        raise NotFoundError("Unknown stage.")
    try:
        result = run_stage(job_id, stage, actor="n8n")
    except TransientProcessingError as exc:
        with service_session() as s:
            job = s.get(ReportAnalysisJob, job_id)
            if job is not None:
                job.attempt += 1
        return {"job_id": str(job_id), "stage": stage, "status": "retry", "retryable": True, "error_code": exc.code, "continue": False}
    except PermanentProcessingError as exc:
        fail_job(job_id, exc.code, exc.user_message)
        return {"job_id": str(job_id), "stage": stage, "status": "failed", "retryable": False, "error_code": exc.code, "continue": False}
    return {
        "job_id": result.job_id,
        "stage": stage,
        "status": result.status,
        "next_stage": result.next_stage,
        "job_status": result.job_status,
        "preliminary_urgency": result.preliminary_urgency,
        "continue": result.next_stage is not None and result.status in ("done", "noop"),
    }


@router.post("/jobs/{job_id}/fail")
def fail(job_id: uuid.UUID, body: InternalFailRequest) -> dict[str, str]:
    fail_job(job_id, body.error_code, body.message)
    return {"status": "failed"}


@router.post("/errors")
def report_error(body: InternalErrorReport) -> dict[str, Any]:
    """Workflow D (error handler): classify, record sanitized diagnostics, decide on retry."""
    message = redact_string(body.error_message or "")[:300]
    transient = any(h in message.lower() for h in TRANSIENT_HINTS)
    retry = transient and body.attempt < 3
    with service_session() as s:
        audit.record(
            s,
            "workflow.error",
            user_id=None,
            actor="n8n",
            resource_type="workflow",
            resource_id=body.workflow,
            metadata={
                "error_code": "transient" if transient else "permanent",
                "attempt": body.attempt,
                "stage": body.node,
                "action": "retry" if retry else "fail",
            },
        )
    if body.job_id and not retry:
        try:
            fail_job(uuid.UUID(body.job_id), "workflow_error", "The processing workflow failed. Please retry.")
        except ValueError:
            pass
    return {
        "classification": "transient" if transient else "permanent",
        "retry": retry,
        "backoff_seconds": min(300, 10 * (2**body.attempt)) if retry else None,
    }


@router.get("/knowledge/sources")
def knowledge_sources() -> dict[str, Any]:
    reg = load_registry()
    return {
        "registry_version": reg.version,
        "sources": [{"id": s.id, "enabled": s.enabled, "source_type": s.source_type} for s in reg.sources.values()],
    }


_ingest_lock = threading.Lock()


@router.post("/knowledge/ingest", status_code=202)
def knowledge_ingest(body: InternalIngestRequest) -> dict[str, Any]:
    reg = load_registry()
    targets = [body.source_id] if body.source_id else [s.id for s in reg.enabled()]
    unknown = [t for t in targets if t not in reg.sources]
    if unknown:
        raise NotFoundError("Unknown source.")
    if not _ingest_lock.acquire(blocking=False):
        return {"status": "already_running"}

    def run() -> None:
        try:
            for sid in targets:
                spec = reg.sources[sid]
                if not spec.enabled:
                    continue
                try:
                    ingest_source(sid, trigger="n8n", mode=body.mode, from_snapshot=body.from_snapshot)
                except Exception as exc:  # noqa: BLE001
                    log.error("ingestion failed", fields={"source": sid, "error": type(exc).__name__})
        finally:
            _ingest_lock.release()

    threading.Thread(target=run, name="knowledge-ingest", daemon=True).start()
    return {"status": "started", "sources": targets, "mode": body.mode}


@router.get("/knowledge/jobs")
def knowledge_jobs(limit: int = 10) -> dict[str, Any]:
    from sqlalchemy import select

    from app.models.tables import KnowledgeIngestionJob

    with service_session() as s:
        rows = s.execute(select(KnowledgeIngestionJob).order_by(KnowledgeIngestionJob.started_at.desc()).limit(min(limit, 50))).scalars()
        jobs = [{"id": str(j.id), "source_id": j.source_id, "mode": j.mode, "status": j.status, "trigger": j.trigger,
                 "stats": j.stats, "finished": j.finished_at is not None} for j in rows]
    running = any(not j["finished"] for j in jobs)
    changed = sum((j["stats"] or {}).get("new_versions", 0) + (j["stats"] or {}).get("archived", 0) + (j["stats"] or {}).get("new", 0)
                  for j in jobs if j["finished"])
    return {"jobs": jobs, "running": running or _ingest_lock.locked(), "documents_changed": changed}


@router.get("/knowledge/review-queue")
def review_queue() -> dict[str, Any]:
    """Documents that are active only on automated provenance review and await clinical review."""
    from sqlalchemy import func, select

    from app.models.tables import MedicalDocument

    with service_session() as s:
        rows = s.execute(select(MedicalDocument.source_id, MedicalDocument.review_status, func.count())
                         .where(MedicalDocument.status.in_(["active", "staged"]))
                         .group_by(MedicalDocument.source_id, MedicalDocument.review_status)).all()
    pending = [{"source_id": r[0], "review_status": r[1], "documents": r[2]} for r in rows if r[1] != "clinician_approved"]
    return {"awaiting_clinical_review": pending, "total": sum(p["documents"] for p in pending)}

