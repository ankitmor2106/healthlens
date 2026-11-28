"""Authentication endpoints (backend-for-frontend: tokens live in httpOnly cookies)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select

from app.core.db import service_session
from app.core.errors import UnauthorizedError
from app.models.tables import Consent, Profile, UserPreferences
from app.schemas.api import (
    AuthResponse,
    EmailRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionRequest,
    TokenRequest,
    UserOut,
)
from app.security.auth import (
    REFRESH_COOKIE,
    CurrentUser,
    clear_session_cookies,
    get_access_token,
    get_current_user,
    set_session_cookies,
)
from app.security.auth_providers import AuthSession, get_auth_provider
from app.services import audit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
CONSENT_VERSION = "2026-11"


def ensure_profile(user_id, email: str | None, display_name: str | None = None, language: str = "en") -> str:  # type: ignore[no-untyped-def]
    with service_session() as s:
        profile = s.get(Profile, user_id)
        if profile is None:
            profile = Profile(id=user_id, display_name=display_name, role="user")
            s.add(profile)
            s.add(UserPreferences(user_id=user_id, language=language))
            s.flush()
        return profile.role


def _record_signup_consents(user_id) -> None:  # type: ignore[no-untyped-def]
    with service_session() as s:
        existing = s.execute(select(Consent.id).where(Consent.user_id == user_id).limit(1)).scalar_one_or_none()
        if existing:
            return
        for ctype in ("terms_of_use", "privacy_policy", "research_prototype_acknowledgement"):
            s.add(Consent(user_id=user_id, consent_type=ctype, version=CONSENT_VERSION, granted=True))


def _session_response(response: Response, session: AuthSession, display_name: str | None = None) -> AuthResponse:
    role = ensure_profile(session.user_id, session.email, display_name)
    csrf = set_session_cookies(response, session)
    return AuthResponse(user=UserOut(id=str(session.user_id), email=session.email, role=role), csrf_token=csrf)


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(body: RegisterRequest, response: Response) -> AuthResponse:
    provider = get_auth_provider()
    result = provider.sign_up(body.email, body.password, body.display_name)
    if result.user_id:
        ensure_profile(result.user_id, body.email, body.display_name, body.language)
        _record_signup_consents(result.user_id)
        with service_session() as s:
            audit.record(s, "auth.registered", user_id=result.user_id, resource_type="user", resource_id=result.user_id)
    if result.session:
        return _session_response(response, result.session, body.display_name)
    # Same response whether or not the address already existed (no account enumeration).
    return AuthResponse(requires_email_verification=True)


@router.post("/login", response_model=AuthResponse)
def login(body: LoginRequest, response: Response) -> AuthResponse:
    session = get_auth_provider().sign_in(body.email, body.password)
    with service_session() as s:
        audit.record(s, "auth.login", user_id=session.user_id, resource_type="user", resource_id=session.user_id)
    return _session_response(response, session)


@router.post("/refresh", response_model=AuthResponse)
def refresh(request: Request, response: Response) -> AuthResponse:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise UnauthorizedError("Session expired. Please sign in again.", code="session_expired")
    try:
        session = get_auth_provider().refresh(token)
    except UnauthorizedError:
        clear_session_cookies(response)
        raise
    return _session_response(response, session)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> Response:
    try:
        get_auth_provider().sign_out(get_access_token(request), request.cookies.get(REFRESH_COOKIE))
    finally:
        clear_session_cookies(response)
    response.status_code = 204
    return response


@router.post("/forgot-password", status_code=202)
def forgot_password(body: EmailRequest) -> dict[str, str]:
    get_auth_provider().request_password_reset(body.email)
    return {"status": "If an account exists for this email, a reset link has been sent."}


@router.post("/reset-password", status_code=200)
def reset_password(body: ResetPasswordRequest, request: Request, response: Response) -> dict[str, str]:
    get_auth_provider().reset_password(
        token=body.token, access_token=None if body.token else get_access_token(request), new_password=body.password
    )
    clear_session_cookies(response)
    return {"status": "Password updated. Please sign in with your new password."}


@router.post("/verify-email", response_model=AuthResponse)
def verify_email(body: TokenRequest, response: Response) -> AuthResponse:
    session = get_auth_provider().verify_email(body.token)
    if session is None:
        return AuthResponse(requires_email_verification=False)
    _record_signup_consents(session.user_id)
    return _session_response(response, session)


@router.post("/resend-verification", status_code=202)
def resend_verification(body: EmailRequest) -> dict[str, str]:
    get_auth_provider().resend_verification(body.email)
    return {"status": "If the account needs verification, a new link has been sent."}


@router.post("/session", response_model=AuthResponse)
def adopt_session(body: SessionRequest, response: Response) -> AuthResponse:
    """Adopt tokens returned to /auth/callback by Supabase (OAuth, email confirmation, recovery)."""
    provider = get_auth_provider()
    claims = provider.verify_access_token(body.access_token)
    session = AuthSession(
        access_token=body.access_token,
        refresh_token=body.refresh_token,
        expires_in=body.expires_in,
        user_id=claims.user_id,
        email=claims.email or "",
    )
    _record_signup_consents(claims.user_id)
    return _session_response(response, session)


@router.get("/oauth/{provider_name}")
def oauth(provider_name: str) -> dict[str, str]:
    return {"url": get_auth_provider().oauth_authorize_url(provider_name)}


@router.get("/me", response_model=AuthResponse)
def me(user: CurrentUser = Depends(get_current_user)) -> AuthResponse:
    return AuthResponse(user=UserOut(id=str(user.id), email=user.email, role=user.role))
