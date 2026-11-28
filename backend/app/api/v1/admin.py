"""Role-protected administration. Admins manage knowledge sources, ingestion, clinical rule
versions and evaluation results and see sanitized system health — never patient records."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.db import service_session
from app.core.errors import NotFoundError
from app.medical_rag.sources import load_registry
from app.models.tables import (
    AuditEvent,
    ClinicalRule,
    ClinicalRuleVersion,
    EvaluationRun,
    KnowledgeIngestionJob,
    KnowledgeReviewRecord,
    MedicalDocument,
    MedicalDocumentChunk,
    MedicalEmbedding,
    Report,
    ReportAnalysisJob,
)
from app.schemas.api import InternalIngestRequest, ReviewRequest
from app.security.auth import CurrentUser, require_admin, require_reviewer
from app.services import audit

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/sources")
def sources(_: CurrentUser = Depends(require_admin)) -> dict[str, Any]:
    reg = load_registry()
    with service_session() as s:
        counts = dict(
            s.execute(
                select(MedicalDocument.source_id, func.count())
                .where(MedicalDocument.status == "active")
                .group_by(MedicalDocument.source_id)
            ).all()
        )
    return {
        "registry_version": reg.version,
        "sources": [
            {
                "id": x.id,
                "name": x.name,
                "organization": x.organization,
                "license": x.license,
                "reuse_terms": x.reuse_terms,
                "authority_tier": x.authority_tier,
                "evidence_category": x.evidence_category,
                "enabled": x.enabled,
                "blocked_reason": x.blocked_reason,
                "active_documents": counts.get(x.id, 0),
            }
            for x in reg.sources.values()
        ],
    }


@router.get("/ingestion-jobs")
def ingestion_jobs(_: CurrentUser = Depends(require_admin), limit: int = Query(20, le=100)) -> list[dict[str, Any]]:
    with service_session() as s:
        rows = s.execute(select(KnowledgeIngestionJob).order_by(KnowledgeIngestionJob.started_at.desc()).limit(limit)).scalars()
        return [
            {
                "id": str(j.id),
                "source_id": j.source_id,
                "trigger": j.trigger,
                "mode": j.mode,
                "status": j.status,
                "stats": j.stats,
                "error": j.error_message,
                "started_at": j.started_at.isoformat(),
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in rows
        ]


@router.post("/ingestion", status_code=202)
def trigger_ingestion(body: InternalIngestRequest, user: CurrentUser = Depends(require_admin)) -> dict[str, Any]:
    from app.api.v1.internal import knowledge_ingest

    with service_session() as s:
        audit.record(
            s,
            "admin.ingestion_triggered",
            user_id=user.id,
            actor="admin",
            resource_type="source",
            resource_id=body.source_id or "all",
            metadata={"action": body.mode},
        )
    return knowledge_ingest(body)


@router.get("/documents")
def documents(
    _: CurrentUser = Depends(require_reviewer), status: str | None = None, source_id: str | None = None, limit: int = Query(100, le=500)
) -> list[dict[str, Any]]:
    with service_session() as s:
        stmt = select(MedicalDocument).order_by(MedicalDocument.ingested_at.desc()).limit(limit)
        if status:
            stmt = stmt.where(MedicalDocument.status == status)
        if source_id:
            stmt = stmt.where(MedicalDocument.source_id == source_id)
        out = []
        for d in s.execute(stmt).scalars():
            chunks = s.execute(select(func.count()).where(MedicalDocumentChunk.document_id == d.id)).scalar_one()
            out.append(
                {
                    "id": str(d.id),
                    "title": d.title,
                    "source_id": d.source_id,
                    "url": d.source_url,
                    "status": d.status,
                    "review_status": d.review_status,
                    "version": d.version,
                    "license": d.license,
                    "evidence_category": d.evidence_category,
                    "associated_tests": d.associated_tests,
                    "chunks": chunks,
                    "last_reviewed_date": d.last_reviewed_date.isoformat() if d.last_reviewed_date else None,
                    "ingested_at": d.ingested_at.isoformat(),
                }
            )
        return out


@router.post("/documents/{document_id}/review")
def review_document(document_id: uuid.UUID, body: ReviewRequest, user: CurrentUser = Depends(require_reviewer)) -> dict[str, str]:
    with service_session() as s:
        doc = s.get(MedicalDocument, document_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if body.review_type == "clinical" and user.role != "clinical_reviewer":
            from app.core.errors import ForbiddenError

            raise ForbiddenError("Only clinical reviewers can record clinical approval.", code="reviewer_required")
        s.add(
            KnowledgeReviewRecord(
                document_id=doc.id,
                reviewer_user_id=user.id,
                reviewer_label=body.reviewer_label,
                review_type=body.review_type,
                decision=body.decision,
                notes=body.notes,
            )
        )
        if body.decision == "rejected":
            doc.review_status, doc.status = "rejected", "archived"
        elif body.review_type == "clinical" and body.decision == "approved":
            doc.review_status = "clinician_approved"
        audit.record(
            s,
            "admin.document_reviewed",
            user_id=user.id,
            actor="admin",
            resource_type="medical_document",
            resource_id=doc.id,
            metadata={"action": body.decision},
        )
        return {"review_status": doc.review_status, "status": doc.status}


@router.get("/clinical-rules")
def clinical_rules(_: CurrentUser = Depends(require_admin)) -> list[dict[str, Any]]:
    with service_session() as s:
        out = []
        for rule in s.execute(select(ClinicalRule).order_by(ClinicalRule.id)).scalars():
            versions = (
                s.execute(
                    select(ClinicalRuleVersion).where(ClinicalRuleVersion.rule_id == rule.id).order_by(ClinicalRuleVersion.version.desc())
                )
                .scalars()
                .all()
            )
            out.append(
                {
                    "id": rule.id,
                    "name": rule.name,
                    "rule_type": rule.rule_type,
                    "analyte_code": rule.analyte_code,
                    "active_version": rule.active_version,
                    "versions": [
                        {
                            "version": v.version,
                            "ruleset_version": v.ruleset_version,
                            "review_status": v.review_status,
                            "approved_by": v.approved_by,
                            "population": v.population,
                            "definition": v.definition,
                            "created_at": v.created_at.isoformat(),
                        }
                        for v in versions
                    ],
                }
            )
        return out


@router.get("/evaluations")
def evaluations(_: CurrentUser = Depends(require_admin), limit: int = Query(20, le=100)) -> list[dict[str, Any]]:
    with service_session() as s:
        rows = s.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(limit)).scalars()
        return [
            {
                "id": str(r.id),
                "suite": r.suite,
                "configuration": r.configuration,
                "metrics": r.metrics,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


@router.get("/system-health")
def system_health(_: CurrentUser = Depends(require_admin)) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(hours=24)
    with service_session() as s:
        jobs = dict(s.execute(select(ReportAnalysisJob.status, func.count()).group_by(ReportAnalysisJob.status)).all())
        failures = dict(
            s.execute(
                select(ReportAnalysisJob.error_code, func.count())
                .where(ReportAnalysisJob.status == "failed", ReportAnalysisJob.updated_at >= since)
                .group_by(ReportAnalysisJob.error_code)
            ).all()
        )
        kb = dict(s.execute(select(MedicalDocument.status, func.count()).group_by(MedicalDocument.status)).all())
        emb = dict(s.execute(select(MedicalEmbedding.model_name, func.count()).group_by(MedicalEmbedding.model_name)).all())
        reports = s.execute(select(func.count(Report.id))).scalar_one()
        errors = s.execute(
            select(func.count(AuditEvent.id)).where(AuditEvent.event_type == "workflow.error", AuditEvent.created_at >= since)
        ).scalar_one()
    return {
        "jobs_by_status": jobs,
        "failures_last_24h": {str(k): v for k, v in failures.items()},
        "knowledge_documents": kb,
        "embeddings": emb,
        "total_reports": reports,
        "workflow_errors_last_24h": errors,
        "note": "Aggregated counts only. No patient data is exposed to administrators.",
    }
