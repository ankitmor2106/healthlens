"""Analysis job lifecycle: creation (duplicate-safe), dispatch to the orchestrator (built-in
worker or n8n), claiming with SKIP LOCKED, bounded retries with exponential backoff, and
recovery of interrupted jobs."""

from __future__ import annotations

import json
import os
import socket
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import service_session
from app.core.errors import ConflictError, PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger
from app.models.tables import Report, ReportAnalysisJob
from app.security.internal import signed_headers
from app.services import audit
from app.services.pipeline import WORKFLOW_VERSION, fail_job, run_stage

log = get_logger(__name__)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def create_job(session: Session, report: Report, *, reason: str = "upload", reuse_extraction: bool = False) -> ReportAnalysisJob:
    """Create a queued job unless an active one exists (idempotent).

    With ``reuse_extraction`` the job starts at normalisation using the rows extracted and
    verified by the previous completed job (used after context/symptom updates)."""
    existing = session.execute(
        select(ReportAnalysisJob).where(
            ReportAnalysisJob.report_id == report.id,
            ReportAnalysisJob.status.in_(["queued", "processing", "requires_clarification"]),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    settings = get_settings()
    job = ReportAnalysisJob(
        report_id=report.id,
        user_id=report.user_id,
        status="queued",
        current_stage="validate",
        idempotency_key=f"{report.id}:{uuid.uuid4().hex[:12]}:{reason}",
        orchestrator=settings.orchestrator,
        workflow_version=WORKFLOW_VERSION,
        stages={},
        stage_outputs={},
    )
    if reuse_extraction:
        prev = session.execute(
            select(ReportAnalysisJob)
            .where(ReportAnalysisJob.report_id == report.id, ReportAnalysisJob.status == "completed")
            .order_by(ReportAnalysisJob.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        raw = (prev.stage_outputs or {}).get("raw_results") if prev else None
        if raw is not None:
            job.current_stage = "normalize"
            job.stage_outputs = {"raw_results": raw, "reused_from_job": str(prev.id)}  # type: ignore[union-attr]
            job.stages = {st: {"status": "done", "reused": True} for st in ("validate", "extract", "verify_extraction")}
    try:
        with session.begin_nested():
            session.add(job)
            session.flush()
    except IntegrityError as exc:
        found = session.execute(
            select(ReportAnalysisJob).where(
                ReportAnalysisJob.report_id == report.id,
                ReportAnalysisJob.status.in_(["queued", "processing", "requires_clarification"]),
            )
        ).scalar_one_or_none()
        if found is None:
            raise ConflictError("An analysis is already running for this report.", code="duplicate_job") from exc
        return found
    report.status = "processing"
    return job


def dispatch(job_id: uuid.UUID) -> None:
    """Hand a job to its orchestrator. The worker polls the database, so only n8n needs a push."""
    settings = get_settings()
    if settings.orchestrator != "n8n":
        wake_worker()
        return
    assert settings.n8n_webhook_url
    body = json.dumps({"job_id": str(job_id), "workflow_version": WORKFLOW_VERSION}).encode()
    path = httpx.URL(settings.n8n_webhook_url).path
    headers = {"Content-Type": "application/json", **signed_headers("POST", path, body)}
    if settings.internal_webhook_secret:
        headers["Authorization"] = f"Bearer {settings.internal_webhook_secret.get_secret_value()}"
    try:
        resp = httpx.post(settings.n8n_webhook_url, content=body, headers=headers, timeout=10.0)
        resp.raise_for_status()
    except httpx.HTTPError:
        log.error("n8n dispatch failed", fields={"job_id": str(job_id)})
        fail_job(job_id, "orchestrator_unavailable", "The processing service is unavailable. Please retry shortly.")


def retry_job(session: Session, job: ReportAnalysisJob) -> ReportAnalysisJob:
    if job.status not in ("failed", "cancelled"):
        raise ConflictError("Only failed jobs can be retried.", code="job_not_retryable")
    report = session.get(Report, job.report_id)
    if report is None:
        raise ConflictError("The report no longer exists.", code="report_deleted")
    return create_job(session, report, reason="retry")


# ---------------------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------------------
_wake = threading.Event()


def wake_worker() -> None:
    _wake.set()


def claim_next() -> uuid.UUID | None:
    settings = get_settings()
    stale = datetime.now(UTC) - timedelta(seconds=settings.job_stale_after_seconds)
    with service_session() as s:
        row = s.execute(
            select(ReportAnalysisJob.id)
            .where(
                ReportAnalysisJob.orchestrator == "worker",
                or_(
                    ReportAnalysisJob.status == "queued",
                    # Recover jobs whose worker died mid-stage.
                    (ReportAnalysisJob.status == "processing") & (ReportAnalysisJob.heartbeat_at < stale),
                ),
                or_(ReportAnalysisJob.next_attempt_at.is_(None), ReportAnalysisJob.next_attempt_at <= datetime.now(UTC)),
            )
            .order_by(ReportAnalysisJob.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if row is None:
            return None
        job = s.get(ReportAnalysisJob, row)
        assert job is not None
        job.status = "processing"
        job.locked_by = WORKER_ID
        job.locked_at = job.heartbeat_at = datetime.now(UTC)
        return job.id


def process_job(job_id: uuid.UUID) -> None:
    settings = get_settings()
    while True:
        try:
            result = run_stage(job_id, actor="worker")
        except TransientProcessingError as exc:
            with service_session() as s:
                job = s.get(ReportAnalysisJob, job_id)
                if job is None:
                    return
                job.attempt += 1
                if job.attempt >= settings.job_stage_max_attempts:
                    pass
                else:
                    backoff = min(300, 5 * (2 ** (job.attempt - 1)))
                    job.status = "queued"
                    job.next_attempt_at = datetime.now(UTC) + timedelta(seconds=backoff)
                    job.error_code = exc.code
                    audit.record(
                        s,
                        "analysis.retry_scheduled",
                        user_id=job.user_id,
                        actor="worker",
                        resource_type="job",
                        resource_id=job.id,
                        metadata={"error_code": exc.code, "attempt": job.attempt},
                    )
                    log.warning(
                        "transient failure; retry scheduled", fields={"job_id": str(job_id), "code": exc.code, "attempt": job.attempt}
                    )
                    return
            fail_job(job_id, exc.code, "A temporary problem prevented the analysis from finishing. Please retry.")
            return
        except PermanentProcessingError as exc:
            fail_job(job_id, exc.code, exc.user_message)
            return
        except Exception as exc:  # noqa: BLE001 - never leave a job stuck in processing
            log.error("unexpected processing error", fields={"job_id": str(job_id), "error": type(exc).__name__})
            fail_job(job_id, "internal_error", "An unexpected error occurred while analysing the report.")
            return
        if result.next_stage is None:
            return


def worker_loop(stop: threading.Event) -> None:
    settings = get_settings()
    log.info("worker started", fields={"worker": WORKER_ID})
    while not stop.is_set():
        try:
            job_id = claim_next()
        except Exception as exc:  # noqa: BLE001 - keep the worker alive through DB blips
            log.error("job claim failed", fields={"error": type(exc).__name__})
            job_id = None
        if job_id is None:
            _wake.wait(timeout=settings.worker_poll_seconds)
            _wake.clear()
            continue
        process_job(job_id)


def start_embedded_worker() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=worker_loop, args=(stop,), name="analysis-worker", daemon=True).start()
    return stop


def db_now(session: Session) -> datetime:
    return session.execute(text("select now()")).scalar_one()


def wait_for_job(job_id: uuid.UUID, timeout: float = 600.0) -> str:
    """Testing helper: block until a job leaves the queued/processing states."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        with service_session() as s:
            job = s.get(ReportAnalysisJob, job_id)
            if job is not None and job.status not in ("queued", "processing"):
                return job.status
        time.sleep(0.5)
    return "timeout"
