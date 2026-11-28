"""Analysis job status, retry, cancellation and clarification."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.v1.reports import job_out
from app.core.db import user_session
from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.models.tables import Report, ReportAnalysisJob
from app.schemas.api import ClarifyRequest, JobOut
from app.security.auth import CurrentUser, get_current_user
from app.services import audit
from app.services.jobs import dispatch, retry_job

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


def _owned_job(s, user: CurrentUser, job_id: uuid.UUID) -> ReportAnalysisJob:  # type: ignore[no-untyped-def]
    job = s.execute(
        select(ReportAnalysisJob).where(ReportAnalysisJob.id == job_id, ReportAnalysisJob.user_id == user.id)
    ).scalar_one_or_none()
    if job is None:
        raise NotFoundError("Job not found.")
    return job


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    with user_session(user.id) as s:
        return job_out(_owned_job(s, user, job_id))


@router.post("/{job_id}/retry", response_model=JobOut, status_code=202)
def retry(job_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    with user_session(user.id) as s:
        new_job = retry_job(s, _owned_job(s, user, job_id))
        s.flush()
        out = job_out(new_job)
        new_id = new_job.id
        audit.record(s, "analysis.retry_requested", user_id=user.id, resource_type="job", resource_id=new_id)
    dispatch(new_id)
    return out


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel(job_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    with user_session(user.id) as s:
        job = _owned_job(s, user, job_id)
        if job.status not in ("queued", "requires_clarification"):
            raise ConflictError("Only queued or paused jobs can be cancelled.", code="job_not_cancellable")
        job.status = "cancelled"
        report = s.get(Report, job.report_id)
        if report is not None and report.status in ("processing", "requires_clarification"):
            report.status = "failed"
        s.flush()
        return job_out(job)


@router.post("/{job_id}/clarify", response_model=JobOut, status_code=202)
def clarify(job_id: uuid.UUID, body: ClarifyRequest, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    """Confirm, correct or exclude values that could not be verified, then resume the job.
    Originals are preserved; user-confirmed values are labelled as such everywhere."""
    with user_session(user.id) as s:
        job = _owned_job(s, user, job_id)
        if job.status != "requires_clarification":
            raise ConflictError("This analysis is not waiting for clarification.", code="not_awaiting_clarification")
        report = s.get(Report, job.report_id)
        assert report is not None
        raw = (job.stage_outputs or {}).get("raw_results", [])
        by_index = {str(r["row_index"]): r for r in raw}
        from app.models.tables import ExtractedTestResult

        ctx = dict(report.context or {})
        confirmations = dict(ctx.get("confirmations") or {})
        for item in body.items:
            row_index = item.row_index
            if row_index is None and item.result_id:
                row = s.execute(
                    select(ExtractedTestResult.row_index).where(
                        ExtractedTestResult.id == uuid.UUID(item.result_id), ExtractedTestResult.report_id == report.id
                    )
                ).scalar_one_or_none()
                row_index = row
            if row_index is None or str(row_index) not in by_index:
                raise ValidationFailed("Unknown result in clarification.", code="unknown_result")
            if item.action == "correct" and not item.value:
                raise ValidationFailed("Please enter the value exactly as printed on the report.", code="value_required")
            confirmations[str(row_index)] = {"action": item.action, "value": item.value, "at": datetime.now(UTC).isoformat()}
        ctx["confirmations"] = confirmations
        if body.skip_remaining:
            # Remaining unverified values stay excluded from the trusted set; the safety engine
            # will report "unable to assess" for anything it cannot evaluate.
            ctx["clarification_skipped"] = True
        report.context = ctx
        job.status = "queued"
        job.current_stage = "normalize"
        job.clarification_items = []
        report.status = "processing"
        audit.record(
            s,
            "analysis.clarified",
            user_id=user.id,
            resource_type="job",
            resource_id=job.id,
            metadata={"count": len(body.items), "action": "skip" if body.skip_remaining else "confirm"},
        )
        s.flush()
        out = job_out(job)
    dispatch(job_id)
    return out
