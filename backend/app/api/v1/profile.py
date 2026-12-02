"""Profile, preferences, consents and account/data deletion."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select

from app.core.consent_versions import AI_PROCESSING_CONSENT_VERSION
from app.core.db import user_session
from app.core.errors import NotFoundError, ValidationFailed
from app.models.tables import Consent, FamilyMember, Profile, UserPreferences
from app.schemas.api import (
    ConsentUpdate,
    DeleteConfirmation,
    FamilyMemberCreate,
    FamilyMemberOut,
    FamilyMemberUpdate,
    ProfileOut,
    ProfileUpdate,
)
from app.security.auth import CurrentUser, clear_session_cookies, get_current_user
from app.services import account, audit

router = APIRouter(prefix="/api/v1", tags=["profile"])

MAX_ACTIVE_FAMILY_MEMBERS = 10


def _family_member_out(member: FamilyMember) -> FamilyMemberOut:
    return FamilyMemberOut(
        id=str(member.id),
        display_name=member.display_name,
        relationship=member.relationship,
        date_of_birth=member.date_of_birth,
        sex=member.sex,
        pregnancy_status=member.pregnancy_status,
        known_conditions=list(member.known_conditions or []),
        is_archived=member.is_archived,
        created_at=member.created_at,
        updated_at=member.updated_at,
    )


def _owned_family_member(s, user_id: uuid.UUID, member_id: uuid.UUID) -> FamilyMember:  # type: ignore[no-untyped-def]
    member = s.execute(
        select(FamilyMember).where(FamilyMember.id == member_id, FamilyMember.user_id == user_id)
    ).scalar_one_or_none()
    if member is None:
        raise NotFoundError("Family member not found.")
    return member


def _ensure_family_capacity(s, user_id: uuid.UUID) -> None:  # type: ignore[no-untyped-def]
    active_count = s.execute(
        select(func.count()).select_from(FamilyMember).where(
            FamilyMember.user_id == user_id, FamilyMember.is_archived.is_(False)
        )
    ).scalar_one()
    if active_count >= MAX_ACTIVE_FAMILY_MEMBERS:
        raise ValidationFailed("You can add up to 10 active family members.", code="family_member_limit")


def _latest_consents(s, user_id) -> dict[str, bool]:  # type: ignore[no-untyped-def]
    rows = s.execute(
        select(Consent.consent_type, Consent.granted, Consent.version)
        .where(Consent.user_id == user_id)
        .order_by(Consent.created_at.asc())
    ).all()
    out: dict[str, bool] = {}
    for ctype, granted, version in rows:
        if ctype == "ai_processing" and version != AI_PROCESSING_CONSENT_VERSION:
            granted = False
        out[ctype] = granted
    return out


def _profile_out(s, user: CurrentUser) -> ProfileOut:  # type: ignore[no-untyped-def]
    profile = s.get(Profile, user.id)
    prefs = s.get(UserPreferences, user.id)
    if profile is None:
        raise NotFoundError("Profile not found.")
    return ProfileOut(
        id=str(user.id),
        email=user.email,
        display_name=profile.display_name,
        date_of_birth=profile.date_of_birth,
        sex=profile.sex,
        pregnancy_status=profile.pregnancy_status,
        known_conditions=list(profile.known_conditions or []),
        role=profile.role,
        language=prefs.language if prefs else "en",
        theme=prefs.theme if prefs else "system",
        reduced_motion=prefs.reduced_motion if prefs else False,
        consents=_latest_consents(s, user.id),
    )


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: CurrentUser = Depends(get_current_user)) -> ProfileOut:
    with user_session(user.id) as s:
        return _profile_out(s, user)


@router.patch("/profile", response_model=ProfileOut)
def update_profile(body: ProfileUpdate, user: CurrentUser = Depends(get_current_user)) -> ProfileOut:
    data = body.model_dump(exclude_unset=True)
    with user_session(user.id) as s:
        profile = s.get(Profile, user.id)
        prefs = s.get(UserPreferences, user.id)
        if profile is None:
            raise NotFoundError("Profile not found.")
        for key in ("display_name", "date_of_birth", "sex", "pregnancy_status", "known_conditions"):
            if key in data:
                setattr(profile, key, data[key])
        if prefs is None:
            prefs = UserPreferences(user_id=user.id)
            s.add(prefs)
        for key in ("language", "theme", "reduced_motion"):
            if key in data and data[key] is not None:
                setattr(prefs, key, data[key])
        s.flush()
        return _profile_out(s, user)


@router.get("/family-members", response_model=list[FamilyMemberOut])
def list_family_members(
    include_archived: bool = Query(False), user: CurrentUser = Depends(get_current_user)
) -> list[FamilyMemberOut]:
    with user_session(user.id) as s:
        stmt = select(FamilyMember).where(FamilyMember.user_id == user.id)
        if not include_archived:
            stmt = stmt.where(FamilyMember.is_archived.is_(False))
        rows = s.execute(stmt.order_by(FamilyMember.is_archived.asc(), FamilyMember.display_name.asc())).scalars().all()
        return [_family_member_out(member) for member in rows]


@router.post("/family-members", response_model=FamilyMemberOut, status_code=201)
def create_family_member(body: FamilyMemberCreate, user: CurrentUser = Depends(get_current_user)) -> FamilyMemberOut:
    with user_session(user.id) as s:
        _ensure_family_capacity(s, user.id)
        member = FamilyMember(user_id=user.id, **body.model_dump())
        s.add(member)
        s.flush()
        audit.record(s, "family_member.created", user_id=user.id, resource_type="family_member", resource_id=member.id)
        return _family_member_out(member)


@router.patch("/family-members/{member_id}", response_model=FamilyMemberOut)
def update_family_member(
    member_id: uuid.UUID, body: FamilyMemberUpdate, user: CurrentUser = Depends(get_current_user)
) -> FamilyMemberOut:
    with user_session(user.id) as s:
        member = _owned_family_member(s, user.id, member_id)
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            if value is not None or key in ("date_of_birth", "sex"):
                setattr(member, key, value)
        s.flush()
        audit.record(s, "family_member.updated", user_id=user.id, resource_type="family_member", resource_id=member.id)
        return _family_member_out(member)


@router.delete("/family-members/{member_id}", response_model=FamilyMemberOut)
def archive_family_member(member_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> FamilyMemberOut:
    """Hide a family profile from new uploads while preserving its existing report history."""
    with user_session(user.id) as s:
        member = _owned_family_member(s, user.id, member_id)
        member.is_archived = True
        s.flush()
        audit.record(s, "family_member.archived", user_id=user.id, resource_type="family_member", resource_id=member.id)
        return _family_member_out(member)


@router.post("/family-members/{member_id}/restore", response_model=FamilyMemberOut)
def restore_family_member(member_id: uuid.UUID, user: CurrentUser = Depends(get_current_user)) -> FamilyMemberOut:
    with user_session(user.id) as s:
        member = _owned_family_member(s, user.id, member_id)
        if member.is_archived:
            _ensure_family_capacity(s, user.id)
            member.is_archived = False
            s.flush()
        audit.record(s, "family_member.restored", user_id=user.id, resource_type="family_member", resource_id=member.id)
        return _family_member_out(member)


@router.get("/consents")
def get_consents(user: CurrentUser = Depends(get_current_user)) -> dict[str, bool]:
    with user_session(user.id) as s:
        return _latest_consents(s, user.id)


@router.post("/consents", status_code=201)
def set_consent(body: ConsentUpdate, user: CurrentUser = Depends(get_current_user)) -> dict[str, bool]:
    with user_session(user.id) as s:
        s.add(Consent(user_id=user.id, consent_type=body.consent_type, version=body.version, granted=body.granted))
        s.flush()
        audit.record(
            s,
            "consent.updated",
            user_id=user.id,
            resource_type="consent",
            resource_id=body.consent_type,
            metadata={"action": "granted" if body.granted else "revoked"},
        )
        return _latest_consents(s, user.id)


@router.delete("/medical-data")
def delete_medical_data(body: DeleteConfirmation, user: CurrentUser = Depends(get_current_user)) -> dict[str, int]:
    return {"deleted_reports": account.delete_all_medical_data(user.id)}


@router.delete("/account", status_code=204)
def delete_account(body: DeleteConfirmation, response: Response, user: CurrentUser = Depends(get_current_user)) -> Response:
    account.delete_account(user.id)
    clear_session_cookies(response)
    response.status_code = 204
    return response
