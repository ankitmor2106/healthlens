"""Membership previews and patient-owned care requests and wellness records."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.db import user_session
from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.models.tables import CarePlan, CareRequest, FamilyMember, UserMembership, WellnessLog
from app.schemas.api import (
    CarePlanInput,
    CarePlanOut,
    CareRequestCreate,
    CareRequestOut,
    MembershipOut,
    MembershipUpdate,
    WellnessLogInput,
    WellnessLogOut,
)
from app.security.auth import CurrentUser, get_current_user
from app.services import audit

router = APIRouter(prefix="/api/v1", tags=["membership and care"])


def _membership_tier(s, user_id: uuid.UUID) -> str:  # type: ignore[no-untyped-def]
    membership = s.get(UserMembership, user_id)
    return membership.tier if membership else "free"


def _owned_family_member(s, user_id: uuid.UUID, member_id: uuid.UUID | None) -> FamilyMember | None:  # type: ignore[no-untyped-def]
    if member_id is None:
        return None
    member = s.execute(
        select(FamilyMember).where(
            FamilyMember.id == member_id,
            FamilyMember.user_id == user_id,
            FamilyMember.is_archived.is_(False),
        )
    ).scalar_one_or_none()
    if member is None:
        raise NotFoundError("Active family profile not found.")
    return member


def _request_out(row: CareRequest, family_name: str | None) -> CareRequestOut:
    return CareRequestOut(
        id=str(row.id),
        request_type=row.request_type,
        provider_type=row.provider_type,
        visit_mode=row.visit_mode,
        preferred_at=row.preferred_at,
        family_member_id=str(row.family_member_id) if row.family_member_id else None,
        family_member_name=family_name,
        note=row.note,
        status=row.status,
        created_at=row.created_at,
    )


def _plan_out(row: CarePlan, family_name: str | None) -> CarePlanOut:
    return CarePlanOut(
        id=str(row.id),
        family_member_id=str(row.family_member_id) if row.family_member_id else None,
        family_member_name=family_name,
        title=row.title,
        focus=row.focus,
        daily_calorie_target=row.daily_calorie_target,
        note=row.note,
        updated_at=row.updated_at,
    )


def _wellness_out(row: WellnessLog, family_name: str | None) -> WellnessLogOut:
    return WellnessLogOut(
        id=str(row.id),
        family_member_id=str(row.family_member_id) if row.family_member_id else None,
        family_member_name=family_name,
        log_date=row.log_date,
        steps=row.steps,
        sleep_minutes=row.sleep_minutes,
        water_ml=row.water_ml,
        mood=row.mood,
        note=row.note,
        updated_at=row.updated_at,
    )


@router.get("/membership", response_model=MembershipOut)
def get_membership(user: CurrentUser = Depends(get_current_user)) -> MembershipOut:
    with user_session(user.id) as s:
        return MembershipOut(tier=_membership_tier(s, user.id), preview=True)  # type: ignore[arg-type]


@router.put("/membership", response_model=MembershipOut)
def update_membership(body: MembershipUpdate, user: CurrentUser = Depends(get_current_user)) -> MembershipOut:
    with user_session(user.id) as s:
        membership = s.get(UserMembership, user.id)
        if membership is None:
            membership = UserMembership(user_id=user.id, tier=body.tier)
            s.add(membership)
        else:
            membership.tier = body.tier
        s.flush()
        audit.record(
            s,
            "membership.preview_selected",
            user_id=user.id,
            resource_type="membership",
            resource_id=user.id,
            metadata={"tier": body.tier},
        )
        return MembershipOut(tier=body.tier, preview=True)


@router.get("/care/requests", response_model=list[CareRequestOut])
def list_care_requests(user: CurrentUser = Depends(get_current_user)) -> list[CareRequestOut]:
    with user_session(user.id) as s:
        rows = s.execute(
            select(CareRequest, FamilyMember.display_name)
            .outerjoin(
                FamilyMember,
                (FamilyMember.id == CareRequest.family_member_id) & (FamilyMember.user_id == CareRequest.user_id),
            )
            .where(CareRequest.user_id == user.id)
            .order_by(CareRequest.created_at.desc())
            .limit(50)
        ).all()
        return [_request_out(row, family_name) for row, family_name in rows]


@router.post("/care/requests", response_model=CareRequestOut, status_code=201)
def create_care_request(body: CareRequestCreate, user: CurrentUser = Depends(get_current_user)) -> CareRequestOut:
    with user_session(user.id) as s:
        tier = _membership_tier(s, user.id)
        if body.request_type == "consultation":
            if tier not in ("premium", "personal"):
                raise ConflictError("Choose a Premium preview to request a consultation.", code="membership_required")
            if not body.provider_type or not body.visit_mode or not body.preferred_at:
                raise ValidationFailed("Choose a clinician type, visit format and preferred time.")
            if body.preferred_at.tzinfo is None or body.preferred_at.utcoffset() is None:
                raise ValidationFailed("Choose a preferred time with a timezone.")
            if body.preferred_at.astimezone(UTC) <= datetime.now(UTC):
                raise ValidationFailed("Choose a time in the future.")
        else:
            if tier != "personal":
                raise ConflictError("Choose a Personal Care preview to request an assigned-care intake.", code="membership_required")
            if body.provider_type is not None or body.visit_mode is not None or body.preferred_at is not None:
                raise ValidationFailed("An assigned-care intake does not include a clinician or appointment time.")
        member = _owned_family_member(s, user.id, body.family_member_id)
        row = CareRequest(
            user_id=user.id,
            family_member_id=body.family_member_id,
            request_type=body.request_type,
            provider_type=body.provider_type,
            visit_mode=body.visit_mode,
            preferred_at=body.preferred_at,
            note=body.note.strip() if body.note else None,
        )
        s.add(row)
        s.flush()
        audit.record(
            s,
            "care.requested",
            user_id=user.id,
            resource_type="care_request",
            resource_id=row.id,
            metadata={"request_type": row.request_type, "provider_type": row.provider_type, "visit_mode": row.visit_mode},
        )
        return _request_out(row, member.display_name if member else None)


@router.post("/care/requests/{request_id}/cancel", response_model=CareRequestOut)
def cancel_care_request(request_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> CareRequestOut:
    with user_session(user.id) as s:
        row = s.execute(select(CareRequest).where(CareRequest.id == request_id, CareRequest.user_id == user.id)).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Care request not found.")
        if row.status != "requested":
            raise ConflictError("This care request has already been closed.")
        row.status = "cancelled"
        s.flush()
        family = s.get(FamilyMember, row.family_member_id) if row.family_member_id else None
        audit.record(s, "care.request_cancelled", user_id=user.id, resource_type="care_request", resource_id=row.id)
        return _request_out(row, family.display_name if family else None)


@router.get("/care/plans", response_model=list[CarePlanOut])
def list_care_plans(user: CurrentUser = Depends(get_current_user)) -> list[CarePlanOut]:
    with user_session(user.id) as s:
        rows = s.execute(
            select(CarePlan, FamilyMember.display_name)
            .outerjoin(FamilyMember, (FamilyMember.id == CarePlan.family_member_id) & (FamilyMember.user_id == CarePlan.user_id))
            .where(CarePlan.user_id == user.id)
            .order_by(CarePlan.updated_at.desc())
        ).all()
        return [_plan_out(row, family_name) for row, family_name in rows]


@router.put("/care/plans", response_model=CarePlanOut)
def save_care_plan(body: CarePlanInput, user: CurrentUser = Depends(get_current_user)) -> CarePlanOut:
    with user_session(user.id) as s:
        if _membership_tier(s, user.id) != "personal":
            raise ConflictError("Choose a Personal Care preview to save an ongoing care plan.", code="membership_required")
        member = _owned_family_member(s, user.id, body.family_member_id)
        row = s.execute(
            select(CarePlan).where(CarePlan.user_id == user.id, CarePlan.family_member_id == body.family_member_id)
        ).scalar_one_or_none()
        if row is None:
            row = CarePlan(user_id=user.id, family_member_id=body.family_member_id, title=body.title, focus=body.focus)
            s.add(row)
        row.title = body.title
        row.focus = body.focus
        row.daily_calorie_target = body.daily_calorie_target
        row.note = body.note.strip() if body.note else None
        s.flush()
        audit.record(s, "care.plan_saved", user_id=user.id, resource_type="care_plan", resource_id=row.id)
        return _plan_out(row, member.display_name if member else None)


@router.get("/wellness/logs", response_model=list[WellnessLogOut])
def list_wellness_logs(
    family_member_id: uuid.UUID | None = None,
    limit: int = Query(30, ge=1, le=90),
    user: CurrentUser = Depends(get_current_user),
) -> list[WellnessLogOut]:
    with user_session(user.id) as s:
        if family_member_id:
            _owned_family_member(s, user.id, family_member_id)
        rows = s.execute(
            select(WellnessLog, FamilyMember.display_name)
            .outerjoin(
                FamilyMember,
                (FamilyMember.id == WellnessLog.family_member_id) & (FamilyMember.user_id == WellnessLog.user_id),
            )
            .where(WellnessLog.user_id == user.id, WellnessLog.family_member_id == family_member_id)
            .order_by(WellnessLog.log_date.desc())
            .limit(limit)
        ).all()
        return [_wellness_out(row, family_name) for row, family_name in rows]


@router.put("/wellness/logs", response_model=WellnessLogOut)
def save_wellness_log(body: WellnessLogInput, user: CurrentUser = Depends(get_current_user)) -> WellnessLogOut:
    if body.log_date > date.today():
        raise ValidationFailed("Choose today or an earlier date.")
    if not any(value is not None for value in (body.steps, body.sleep_minutes, body.water_ml, body.mood, body.note)):
        raise ValidationFailed("Add at least one wellness value before saving.")
    with user_session(user.id) as s:
        member = _owned_family_member(s, user.id, body.family_member_id)
        row = s.execute(
            select(WellnessLog).where(
                WellnessLog.user_id == user.id,
                WellnessLog.family_member_id == body.family_member_id,
                WellnessLog.log_date == body.log_date,
            )
        ).scalar_one_or_none()
        if row is None:
            row = WellnessLog(user_id=user.id, family_member_id=body.family_member_id, log_date=body.log_date)
            s.add(row)
        for field in ("steps", "sleep_minutes", "water_ml", "mood", "note"):
            value = getattr(body, field)
            if value is not None:
                setattr(row, field, value.strip() if field == "note" else value)
        s.flush()
        audit.record(s, "wellness.log_saved", user_id=user.id, resource_type="wellness_log", resource_id=row.id)
        return _wellness_out(row, member.display_name if member else None)
