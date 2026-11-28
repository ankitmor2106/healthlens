"""Request authentication: cookie/bearer token extraction, CSRF, and user dependencies."""

from __future__ import annotations

import hmac
import secrets
import uuid
from dataclasses import dataclass

from fastapi import Depends, Request, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import service_session
from app.core.errors import ForbiddenError, UnauthorizedError
from app.models.tables import Profile
from app.security.auth_providers import AuthSession, get_auth_provider

ACCESS_COOKIE = "hl_access"
REFRESH_COOKIE = "hl_refresh"
CSRF_COOKIE = "hl_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(slots=True)
class CurrentUser:
    id: uuid.UUID
    email: str | None
    role: str  # application role from profiles: user | admin | clinical_reviewer
    via_cookie: bool


def set_session_cookies(response: Response, session: AuthSession) -> str:
    settings = get_settings()
    response.set_cookie(
        ACCESS_COOKIE,
        session.access_token,
        max_age=session.expires_in,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        session.refresh_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api/v1/auth",
    )
    csrf = secrets.token_urlsafe(24)
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    return csrf


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth", secure=settings.cookie_secure, httponly=True, samesite="strict")
    response.delete_cookie(CSRF_COOKIE, path="/", secure=settings.cookie_secure, samesite="strict")


def _extract_token(request: Request) -> tuple[str | None, bool]:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip(), False
    cookie = request.cookies.get(ACCESS_COOKIE)
    return (cookie, True) if cookie else (None, False)


def verify_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not hmac.compare_digest(cookie, header):
        raise ForbiddenError("Security check failed. Please refresh the page and try again.", code="csrf_failed")


def _load_role(user_id: uuid.UUID) -> str:
    with service_session() as s:
        role = s.execute(select(Profile.role).where(Profile.id == user_id)).scalar_one_or_none()
    return role or "user"


def get_current_user(request: Request) -> CurrentUser:
    token, via_cookie = _extract_token(request)
    if not token:
        raise UnauthorizedError("Please sign in to continue.", code="not_authenticated")
    claims = get_auth_provider().verify_access_token(token)
    if via_cookie:
        verify_csrf(request)
    user = CurrentUser(id=claims.user_id, email=claims.email, role=_load_role(claims.user_id), via_cookie=via_cookie)
    request.state.user_id = str(user.id)
    return user


def get_access_token(request: Request) -> str | None:
    return _extract_token(request)[0]


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "admin":
        raise ForbiddenError("Administrator access required.", code="admin_required")
    return user


def require_reviewer(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role not in ("admin", "clinical_reviewer"):
        raise ForbiddenError("Clinical reviewer access required.", code="reviewer_required")
    return user
