"""Account and medical-data deletion (retention policy: immediate hard delete of reports,
files and derived analyses; audit events are retained without personal data)."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select

from app.core.db import service_session
from app.core.logging import get_logger
from app.models.tables import CarePlan, CareRequest, FamilyMember, Report, UserFeedback, UserMembership, WellnessLog
from app.security.auth_providers import get_auth_provider
from app.services import audit
from app.services.storage import get_storage

log = get_logger(__name__)


def delete_report(user_id: uuid.UUID, report_id: uuid.UUID) -> bool:
    with service_session() as s:
        report = s.execute(select(Report).where(Report.id == report_id, Report.user_id == user_id)).scalar_one_or_none()
        if report is None:
            return False
        path = report.storage_path
        s.delete(report)  # cascades to pages, results, jobs, analyses, findings, citations, evaluations
        audit.record(s, "report.deleted", user_id=user_id, resource_type="report", resource_id=report_id)
    try:
        get_storage().delete(path)
    except Exception as exc:  # noqa: BLE001 - DB rows are gone; record orphan for cleanup
        log.error("storage delete failed after report deletion", fields={"error": type(exc).__name__})
    return True


def delete_all_medical_data(user_id: uuid.UUID) -> int:
    with service_session() as s:
        reports = list(s.execute(select(Report.id, Report.storage_path).where(Report.user_id == user_id)).all())
        s.execute(delete(Report).where(Report.user_id == user_id))
        s.execute(delete(CareRequest).where(CareRequest.user_id == user_id))
        s.execute(delete(CarePlan).where(CarePlan.user_id == user_id))
        s.execute(delete(WellnessLog).where(WellnessLog.user_id == user_id))
        s.execute(delete(UserMembership).where(UserMembership.user_id == user_id))
        s.execute(delete(FamilyMember).where(FamilyMember.user_id == user_id))
        s.execute(delete(UserFeedback).where(UserFeedback.user_id == user_id))
        audit.record(
            s, "medical_data.deleted", user_id=user_id, resource_type="user", resource_id=user_id, metadata={"count": len(reports)}
        )
    storage = get_storage()
    for _, path in reports:
        try:
            storage.delete(path)
        except Exception as exc:  # noqa: BLE001
            log.error("storage delete failed", fields={"error": type(exc).__name__})
    return len(reports)


def delete_account(user_id: uuid.UUID) -> None:
    count = delete_all_medical_data(user_id)
    with service_session() as s:
        audit.record(s, "account.deletion_requested", user_id=user_id, resource_type="user", resource_id=user_id, metadata={"count": count})
    # Deleting the auth user cascades to profiles, preferences and consents (FK on delete cascade);
    # audit_events.user_id is set to NULL.
    get_auth_provider().delete_user(user_id)
    with service_session() as s:
        audit.record(s, "account.deleted", user_id=None, actor="system", resource_type="user", resource_id=None)
