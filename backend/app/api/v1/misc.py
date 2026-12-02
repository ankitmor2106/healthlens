"""Trends, healthcare discovery, file download, feedback and public configuration."""

from __future__ import annotations

import io
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import user_session
from app.core.errors import NotFoundError, ValidationFailed
from app.models.tables import Consent, FamilyMember, UserFeedback, UserPreferences
from app.schemas.api import FacilitySearchRequest, FeedbackRequest
from app.security.auth import CurrentUser, get_current_user
from app.services import audit
from app.services.facilities import SearchRequest, search_facilities
from app.services.storage import LocalEncryptedStorage, get_storage
from app.services.trends import trend_series

router = APIRouter(prefix="/api/v1", tags=["misc"])


@router.get("/config/public")
def public_config() -> dict[str, object]:
    return get_settings().public_config()


@router.get("/trends")
def trends(
    analyte: str | None = Query(None, max_length=40),
    family_member_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, object]:
    with user_session(user.id) as s:
        if family_member_id is not None:
            member = s.execute(
                select(FamilyMember.id).where(FamilyMember.id == family_member_id, FamilyMember.user_id == user.id)
            ).scalar_one_or_none()
            if member is None:
                raise NotFoundError("Family member not found.")
        prefs = s.get(UserPreferences, user.id)
        return trend_series(s, user.id, analyte, prefs.language if prefs else "en", family_member_id)


@router.post("/medical-care/search")
def medical_care_search(body: FacilitySearchRequest, user: CurrentUser = Depends(get_current_user)) -> dict[str, object]:
    if body.latitude is not None or body.longitude is not None:
        if body.latitude is None or body.longitude is None:
            raise ValidationFailed("Both latitude and longitude are required.")
        if not body.location_consent:
            raise ValidationFailed("Location consent is required to search near your current position.", code="location_consent_required")
        if get_settings().google_maps_api_key is not None:
            with user_session(user.id) as s:
                s.add(Consent(user_id=user.id, consent_type="location_use", version="2026-11", granted=True))
    elif not body.query_text:
        raise ValidationFailed("Enter a city or PIN code, or share your location.", code="location_required")
    result = search_facilities(
        SearchRequest(care_type=body.care_type, latitude=body.latitude, longitude=body.longitude, query_text=body.query_text)
    )
    with user_session(user.id) as s:
        # Location itself is never stored or logged.
        audit.record(
            s,
            "care.search",
            user_id=user.id,
            resource_type="facility_search",
            metadata={"count": len(result["facilities"]), "action": result["searched_by"]},
        )
    return result


@router.get("/files/{token}")
def download_file(token: str, user: CurrentUser = Depends(get_current_user)) -> StreamingResponse:
    storage = get_storage()
    if not isinstance(storage, LocalEncryptedStorage):
        raise NotFoundError("Not available.")
    data = storage.resolve_token(token, str(user.id))
    content = storage.get(data["p"])
    safe_name = "".join(ch for ch in data["n"] if ch.isalnum() or ch in "._- ")[:100] or "report"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=data["t"],
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; object-src 'self'; plugin-types application/pdf",
        },
    )


@router.post("/feedback", status_code=201)
def feedback(body: FeedbackRequest, user: CurrentUser = Depends(get_current_user)) -> dict[str, str]:
    with user_session(user.id) as s:
        fb = UserFeedback(
            user_id=user.id,
            analysis_id=uuid.UUID(body.analysis_id) if body.analysis_id else None,
            rating=body.rating,
            category=body.category,
            comment=body.comment,
        )
        s.add(fb)
        s.flush()
        return {"id": str(fb.id)}
