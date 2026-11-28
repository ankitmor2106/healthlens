"""Profile, preferences, consents and account/data deletion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core.db import user_session
from app.core.errors import NotFoundError
from app.models.tables import Consent, Profile, UserPreferences
from app.schemas.api import ConsentUpdate, DeleteConfirmation, ProfileOut, ProfileUpdate
from app.security.auth import CurrentUser, clear_session_cookies, get_current_user
from app.services import account, audit

router = APIRouter(prefix="/api/v1", tags=["profile"])


def _latest_consents(s, user_id) -> dict[str, bool]:  # type: ignore[no-untyped-def]
    rows = s.execute(
        select(Consent.consent_type, Consent.granted).where(Consent.user_id == user_id).order_by(Consent.created_at.asc())
    ).all()
    out: dict[str, bool] = {}
    for ctype, granted in rows:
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
