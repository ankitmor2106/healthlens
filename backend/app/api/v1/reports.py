"""Medical report endpoints: upload, list/search, details, analysis, download, deletion."""

from __future__ import annotations

import io
import json
import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.clinical_engine.safety import assess
from app.core.config import get_settings
from app.core.db import user_session
from app.core.errors import AppError, NotFoundError, ValidationFailed
from app.document_intelligence.validation import safe_display_name, validate_upload
from app.models.tables import Consent, FamilyMember, Report, ReportAnalysis, ReportAnalysisJob
from app.schemas.api import JobOut, Page, ReportContextUpdate, ReportOut, UploadResponse
from app.security.auth import CurrentUser, get_current_user
from app.services import audit
from app.services.account import delete_report
from app.services.context import build_context, load_results
from app.services.jobs import create_job, dispatch
from app.services.pdf_summary import render_summary_pdf
from app.services.storage import get_storage

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

STAGE_LABELS = {
    "validate": "uploading",
    "extract": "extracting",
    "verify_extraction": "verifying_results",
    "normalize": "verifying_results",
    "safety": "checking_safety",
    "retrieve": "retrieving_evidence",
    "interpret": "generating_explanations",
    "verify_claims": "checking_citations",
    "finalize": "saving",
}


def job_out(job: ReportAnalysisJob) -> JobOut:
    from app.services.pipeline import STAGES

    stages = []
    for st in STAGES:
        info = (job.stages or {}).get(st, {})
        state = info.get("status", "pending")
        if job.current_stage == st and job.status == "processing" and state != "done":
            state = "running"
        stages.append(
            {
                "key": st,
                "label": STAGE_LABELS[st],
                "status": state,
                "duration_ms": info.get("duration_ms"),
                "error_code": info.get("error_code"),
            }
        )
    return JobOut(
        id=str(job.id),
        report_id=str(job.report_id),
        status=job.status,
        current_stage=job.current_stage,
        stages=stages,
        preliminary_urgency=job.preliminary_urgency,
        clarification_items=list(job.clarification_items or []),
        error_code=job.error_code,
        error_message=job.error_message,
        orchestrator=job.orchestrator,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
    )


def _latest_job(s: Session, report_id: uuid.UUID) -> ReportAnalysisJob | None:
    return s.execute(
        select(ReportAnalysisJob).where(ReportAnalysisJob.report_id == report_id).order_by(ReportAnalysisJob.created_at.desc()).limit(1)
    ).scalar_one_or_none()


def _latest_analysis(s: Session, report_id: uuid.UUID) -> ReportAnalysis | None:
    return s.execute(
        select(ReportAnalysis).where(ReportAnalysis.report_id == report_id).order_by(ReportAnalysis.version.desc()).limit(1)
    ).scalar_one_or_none()


def report_out(s: Session, r: Report, include_job: bool = True) -> ReportOut:
    analysis = _latest_analysis(s, r.id)
    job = _latest_job(s, r.id) if include_job else None
    family_member = s.get(FamilyMember, r.family_member_id) if r.family_member_id else None
    return ReportOut(
        id=str(r.id),
        display_name=r.display_name,
        mime_type=r.mime_type,
        file_size_bytes=r.file_size_bytes,
        page_count=r.page_count,
        upload_source=r.upload_source,
        report_date=r.report_date,
        report_type=r.report_type,
        lab_name=r.lab_name,
        extraction_method=r.extraction_method,
        status=r.status,
        is_demo=r.is_demo,
        created_at=r.created_at,
        family_member_id=str(r.family_member_id) if r.family_member_id else None,
        family_member_name=family_member.display_name if family_member else None,
        urgency_level=analysis.urgency_level if analysis else (job.preliminary_urgency if job else None),
        latest_job=job_out(job) if job else None,
    )


def get_owned_report(s: Session, user: CurrentUser, report_id: uuid.UUID) -> Report:
    # RLS already restricts rows; the explicit owner filter is defence in depth.
    report = s.execute(select(Report).where(Report.id == report_id, Report.user_id == user.id)).scalar_one_or_none()
    if report is None:
        raise NotFoundError("Report not found.")
    return report


@router.post("", response_model=UploadResponse, status_code=201)
async def upload_report(
    response: Response,
    file: UploadFile = File(...),
    upload_source: Literal["file", "camera"] = Form("file"),
    consent_medical_processing: bool = Form(...),
    subject_is_account_holder: bool = Form(True),
    family_member_id: uuid.UUID | None = Form(None),
    user: CurrentUser = Depends(get_current_user),
) -> UploadResponse:
    settings = get_settings()
    if not consent_medical_processing:
        raise ValidationFailed("Please confirm consent to process this medical report.", code="consent_required")
    data = await file.read(settings.max_upload_bytes + 1)
    validated = validate_upload(data, file.content_type)
    display = safe_display_name(file.filename, f"report-{datetime.now(UTC):%Y%m%d}.{validated.extension}")
    with user_session(user.id) as s:
        family_member = None
        if family_member_id is not None:
            family_member = s.execute(
                select(FamilyMember).where(
                    FamilyMember.id == family_member_id,
                    FamilyMember.user_id == user.id,
                    FamilyMember.is_archived.is_(False),
                )
            ).scalar_one_or_none()
            if family_member is None:
                raise NotFoundError("Family member not found.")
        s.add(Consent(user_id=user.id, consent_type="medical_data_processing", version="2026-11", granted=True))
        duplicate_stmt = select(Report).where(Report.user_id == user.id, Report.sha256 == validated.sha256)
        duplicate_stmt = duplicate_stmt.where(
            Report.family_member_id == family_member_id
            if family_member_id is not None
            else Report.family_member_id.is_(None)
        )
        existing = s.execute(duplicate_stmt).scalar_one_or_none()
        if existing is not None:
            job = _latest_job(s, existing.id)
            audit.record(
                s, "report.duplicate_upload", user_id=user.id, resource_type="report", resource_id=existing.id, metadata={"duplicate": True}
            )
            response.status_code = 200
            return UploadResponse(report=report_out(s, existing), job=job_out(job) if job else None, duplicate=True)
        report_id = uuid.uuid4()
        path = f"{user.id}/{report_id}/{uuid.uuid4().hex}.{validated.extension}"
        get_storage().put(path, data, validated.mime_type)
        report = Report(
            id=report_id,
            user_id=user.id,
            display_name=display,
            storage_path=path,
            mime_type=validated.mime_type,
            file_size_bytes=validated.size_bytes,
            sha256=validated.sha256,
            family_member_id=family_member_id,
            page_count=validated.page_count,
            upload_source=upload_source,
            status="uploaded",
            is_demo=settings.demo_mode,
            context={
                "subject_is_account_holder": subject_is_account_holder and family_member is None,
                "upload_warnings": validated.warnings,
            },
        )
        s.add(report)
        s.flush()
        job = create_job(s, report)
        s.flush()
        audit.record(
            s,
            "report.uploaded",
            user_id=user.id,
            resource_type="report",
            resource_id=report.id,
            metadata={"mime_type": validated.mime_type, "pages": validated.page_count, "size_bytes": validated.size_bytes},
        )
        out = UploadResponse(report=report_out(s, report), job=job_out(job))
        job_id = job.id
    dispatch(job_id)
    return out


@router.get("", response_model=Page[ReportOut])
def list_reports(
    user: CurrentUser = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, max_length=100),
    report_type: str | None = Query(None, max_length=20),
    status: str | None = Query(None, max_length=30),
    date_from: date | None = None,
    date_to: date | None = None,
    sort: Literal["created_desc", "created_asc", "report_date_desc"] = "created_desc",
    family_member_id: uuid.UUID | None = None,
    subject_is_account_holder: bool | None = Query(None),
) -> Page[ReportOut]:
    with user_session(user.id) as s:
        stmt = select(Report).where(Report.user_id == user.id)
        if family_member_id is not None and subject_is_account_holder is not None:
            raise ValidationFailed("Choose either a family member or the account holder.")
        if family_member_id is not None:
            stmt = stmt.where(Report.family_member_id == family_member_id)
        elif subject_is_account_holder is True:
            stmt = stmt.where(
                Report.family_member_id.is_(None),
                or_(
                    Report.context["subject_is_account_holder"].astext.is_(None),
                    Report.context["subject_is_account_holder"].astext == "true",
                ),
            )
        elif subject_is_account_holder is False:
            stmt = stmt.where(
                Report.family_member_id.is_(None),
                Report.context["subject_is_account_holder"].astext == "false",
            )
        if q:
            like = f"%{q.replace('%', '').replace('_', '')}%"
            stmt = stmt.where(or_(Report.display_name.ilike(like), Report.lab_name.ilike(like)))
        if report_type:
            stmt = stmt.where(Report.report_type == report_type)
        if status:
            stmt = stmt.where(Report.status == status)
        if date_from:
            stmt = stmt.where(func.coalesce(Report.report_date, func.date(Report.created_at)) >= date_from)
        if date_to:
            stmt = stmt.where(func.coalesce(Report.report_date, func.date(Report.created_at)) <= date_to)
        total = s.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        order = {
            "created_desc": Report.created_at.desc(),
            "created_asc": Report.created_at.asc(),
            "report_date_desc": func.coalesce(Report.report_date, func.date(Report.created_at)).desc(),
        }[sort]
        rows = s.execute(stmt.order_by(order).offset((page - 1) * page_size).limit(page_size)).scalars().all()
        return Page[ReportOut](items=[report_out(s, r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/{report_id}")
def get_report(report_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        results = load_results(s, report.id)
        return {
            "report": report_out(s, report).model_dump(mode="json"),
            "results": [
                r.model_dump(
                    mode="json",
                    include={
                        "id",
                        "analyte_code",
                        "normalized_name",
                        "original_name",
                        "raw_value_text",
                        "unit_original",
                        "reference_range_text",
                        "interpretation",
                        "verification_status",
                        "is_calculated",
                        "page_number",
                        "lab_flag",
                        "category",
                    },
                )
                for r in results
            ],
            "quality_flags": (report.context or {}).get("quality_flags", []),
        }


@router.delete("/{report_id}", status_code=204)
def remove_report(report_id: uuid.UUID, response: Response, user: CurrentUser = Depends(get_current_user)) -> Response:
    if not delete_report(user.id, report_id):
        raise NotFoundError("Report not found.")
    response.status_code = 204
    return response


@router.post("/{report_id}/analyze", status_code=202)
def reanalyze(report_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> JobOut:
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        job = create_job(s, report, reason="reanalyze")
        s.flush()
        out = job_out(job)
        job_id = job.id
    dispatch(job_id)
    return out


@router.get("/{report_id}/analysis")
def get_analysis(report_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        family_member = s.get(FamilyMember, report.family_member_id) if report.family_member_id else None
        analysis = _latest_analysis(s, report.id)
        job = _latest_job(s, report.id)
        if analysis is None:
            raise NotFoundError(
                "No analysis is available for this report yet.",
                code="analysis_not_ready",
                details={"job_status": job.status if job else None},
            )
        # While a re-analysis is running the newest version only has a (preliminary) safety
        # assessment; keep showing the last completed explanation next to the newest safety result.
        content = analysis
        if not analysis.interpretation:
            previous = s.execute(
                select(ReportAnalysis)
                .where(ReportAnalysis.report_id == report.id, ReportAnalysis.status == "completed",
                       ReportAnalysis.interpretation.is_not(None))
                .order_by(ReportAnalysis.version.desc())
                .limit(1)
            ).scalar_one_or_none()
            content = previous or analysis
        return {
            "id": str(analysis.id),
            "report_id": str(report.id),
            "family_member_name": family_member.display_name if family_member else None,
            "version": analysis.version,
            "status": analysis.status,
            "urgency_level": analysis.urgency_level,
            "safety": analysis.safety,
            "view": content.interpretation,
            "education": content.education,
            "view_version": content.version if content.interpretation else None,
            "reanalysis_in_progress": content is not analysis,
            "generation_mode": content.generation_mode,
            "provider": content.provider,
            "model": content.model,
            "is_demo": analysis.is_demo or content.is_demo,
            "requires_professional_review": content.requires_professional_review,
            "versions": {
                "rules": analysis.rules_version,
                "prompt": analysis.prompt_version,
                "knowledge": analysis.knowledge_version,
                "embedding_model": analysis.embedding_model,
                "reranker_model": analysis.reranker_model,
            },
            "created_at": analysis.created_at.isoformat(),
            "job": job_out(job).model_dump(mode="json") if job else None,
        }


@router.get("/{report_id}/analysis/download")
def download_analysis(
    report_id: uuid.UUID, format: Literal["pdf", "json"] = "pdf", user: CurrentUser = Depends(get_current_user)
) -> StreamingResponse:
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        analysis = _latest_analysis(s, report.id)
        if analysis is None or analysis.status != "completed" or not analysis.interpretation:
            raise AppError("The analysis is not complete yet.", code="analysis_not_ready", status_code=409)
        audit.record(
            s, "analysis.downloaded", user_id=user.id, resource_type="analysis", resource_id=analysis.id, metadata={"action": format}
        )
        name = f"healthlens-analysis-{report.id.hex[:8]}"
        if format == "json":
            payload = json.dumps(
                {"analysis": analysis.interpretation, "safety": analysis.safety, "education": analysis.education},
                ensure_ascii=False,
                indent=2,
            ).encode()
            return StreamingResponse(
                io.BytesIO(payload), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}.json"'}
            )
        pdf = render_summary_pdf(analysis.interpretation, analysis.safety, report.display_name)
        return StreamingResponse(
            io.BytesIO(pdf), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'}
        )


@router.get("/{report_id}/file")
def original_file_link(report_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        audit.record(s, "report.file_accessed", user_id=user.id, resource_type="report", resource_id=report.id)
        url = get_storage().signed_url(report.storage_path, str(user.id), report.display_name, report.mime_type)
    return {"url": url, "expires_in": get_settings().signed_url_ttl_seconds}


@router.post("/{report_id}/context")
def update_context(report_id: uuid.UUID, body: ReportContextUpdate, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    """Record the emergency symptom check / context and return an immediate deterministic
    safety reassessment (no AI involved), then refresh the full analysis in the background."""
    from app.clinical_engine.safety import get_rules

    valid = set(get_rules().symptoms)
    unknown = [x for x in body.symptoms if x not in valid]
    if unknown:
        raise ValidationFailed("Unknown symptom code.", details={"codes": unknown[:5]})
    with user_session(user.id) as s:
        report = get_owned_report(s, user, report_id)
        ctx = dict(report.context or {})
        ctx["symptoms"] = body.symptoms
        ctx["symptom_check_completed"] = body.symptom_check_completed
        if body.results_are_current is not None:
            ctx["results_are_current"] = body.results_are_current
        if body.pregnancy_status is not None:
            ctx["pregnancy_status"] = body.pregnancy_status
        report.context = ctx
        s.flush()
        results = load_results(s, report.id)
        from app.models.tables import UserPreferences

        prefs = s.get(UserPreferences, user.id)
        safety = assess(
            results, build_context(s, report), report_type=report.report_type or "unknown", language=prefs.language if prefs else "en"
        )
        analysis = _latest_analysis(s, report.id)
        if analysis is not None:
            analysis.safety = safety.model_dump(mode="json")
            analysis.urgency_level = safety.urgency.value
        audit.record(
            s,
            "report.context_updated",
            user_id=user.id,
            resource_type="report",
            resource_id=report.id,
            metadata={"urgency": safety.urgency.value, "count": len(body.symptoms)},
        )
        job = None
        active = s.execute(
            select(ReportAnalysisJob).where(
                ReportAnalysisJob.report_id == report.id, ReportAnalysisJob.status.in_(["queued", "processing", "requires_clarification"])
            )
        ).scalar_one_or_none()
        if active is None and report.status == "analyzed":
            job = create_job(s, report, reason="context", reuse_extraction=True)
            s.flush()
        job_id = job.id if job else None
        out = {"safety": safety.model_dump(mode="json"), "job_id": str(job_id) if job_id else None}
    if job_id:
        dispatch(job_id)
    return out
