"""Authentication providers.

``SupabaseAuthProvider`` proxies Supabase Auth (GoTrue) REST endpoints and verifies
Supabase-issued JWTs (JWKS or legacy HS256 secret). ``LocalAuthProvider`` implements the same
contract against the local ``auth`` schema shim so that the application can be developed and
tested without a hosted Supabase project. Both issue tokens with the same claim shape
(``sub``, ``email``, ``role=authenticated``, ``aud=authenticated``).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select, update

from app.core.config import Settings, get_settings
from app.core.db import service_session
from app.core.errors import (
    AppError,
    ConfigurationMissing,
    ConflictError,
    RateLimited,
    ServiceUnavailable,
    UnauthorizedError,
    ValidationFailed,
)
from app.core.logging import get_logger
from app.models.tables import AuthUser, LocalToken
from app.security.passwords import hash_password, password_problems, verify_password
from app.services.mailer import send_email

log = get_logger(__name__)

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


@dataclass(slots=True)
class TokenClaims:
    user_id: uuid.UUID
    email: str | None
    role: str
    expires_at: datetime


@dataclass(slots=True)
class AuthSession:
    access_token: str
    refresh_token: str
    expires_in: int
    user_id: uuid.UUID
    email: str


@dataclass(slots=True)
class SignUpResult:
    user_id: uuid.UUID | None
    requires_email_verification: bool
    session: AuthSession | None


class AuthProvider(Protocol):
    name: str

    def sign_up(self, email: str, password: str, display_name: str | None) -> SignUpResult: ...
    def sign_in(self, email: str, password: str) -> AuthSession: ...
    def refresh(self, refresh_token: str) -> AuthSession: ...
    def sign_out(self, access_token: str | None, refresh_token: str | None) -> None: ...
    def request_password_reset(self, email: str) -> None: ...
    def reset_password(self, *, token: str | None, access_token: str | None, new_password: str) -> None: ...
    def verify_email(self, token: str) -> AuthSession | None: ...
    def resend_verification(self, email: str) -> None: ...
    def verify_access_token(self, token: str) -> TokenClaims: ...
    def delete_user(self, user_id: uuid.UUID) -> None: ...
    def oauth_authorize_url(self, provider: str) -> str: ...


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _check_password(password: str) -> None:
    problems = password_problems(password)
    if problems:
        raise ValidationFailed(" ".join(problems), code="weak_password")


# ---------------------------------------------------------------------------------------
# Local provider
# ---------------------------------------------------------------------------------------
class LocalAuthProvider:
    name = "local"
    issuer = "healthlens-local"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._secret = settings.local_jwt_secret.get_secret_value()

    # -- tokens ------------------------------------------------------------------------
    def _issue_access(self, user: AuthUser) -> str:
        now = datetime.now(UTC)
        claims = {
            "sub": str(user.id),
            "email": user.email,
            "role": "authenticated",
            "aud": "authenticated",
            "iss": self.issuer,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=self.settings.access_token_ttl_seconds)).timestamp()),
            "jti": secrets.token_hex(8),
        }
        return jwt.encode(claims, self._secret, algorithm="HS256")

    def _new_one_time_token(self, session: Any, user_id: uuid.UUID, purpose: str, ttl: timedelta) -> str:
        raw = secrets.token_urlsafe(32)
        session.add(
            LocalToken(
                user_id=user_id,
                purpose=purpose,
                token_hash=_hash_token(raw),
                expires_at=datetime.now(UTC) + ttl,
            )
        )
        return raw

    def _session_for(self, session: Any, user: AuthUser) -> AuthSession:
        refresh = self._new_one_time_token(session, user.id, "refresh", timedelta(seconds=self.settings.refresh_token_ttl_seconds))
        return AuthSession(
            access_token=self._issue_access(user),
            refresh_token=refresh,
            expires_in=self.settings.access_token_ttl_seconds,
            user_id=user.id,
            email=user.email,
        )

    def _consume(self, session: Any, raw: str, purpose: str) -> LocalToken:
        token = session.execute(
            select(LocalToken).where(LocalToken.token_hash == _hash_token(raw), LocalToken.purpose == purpose).with_for_update()
        ).scalar_one_or_none()
        if token is None or token.expires_at < datetime.now(UTC):
            raise UnauthorizedError("This link or session is invalid or has expired.", code="invalid_token")
        if token.used_at is not None:
            if purpose == "refresh":
                # Refresh-token reuse: revoke every refresh token for the user in an independent,
                # committed transaction (the caller's transaction rolls back when we raise).
                with service_session() as revoke:
                    revoke.execute(
                        update(LocalToken)
                        .where(LocalToken.user_id == token.user_id, LocalToken.purpose == "refresh", LocalToken.used_at.is_(None))
                        .values(used_at=datetime.now(UTC))
                    )
                log.warning("refresh token reuse detected", fields={"user_id": str(token.user_id)})
            raise UnauthorizedError("This link or session is invalid or has expired.", code="invalid_token")
        token.used_at = datetime.now(UTC)
        return token

    def _send_verification(self, session: Any, user: AuthUser) -> None:
        raw = self._new_one_time_token(session, user.id, "verify_email", timedelta(hours=24))
        link = f"{self.settings.app_url}/verify-email?token={raw}"
        send_email(
            to=user.email,
            subject="Verify your HealthLens AI account",
            body=(
                "Welcome to HealthLens AI (research prototype).\n\n"
                f"Verify your email address by opening this link within 24 hours:\n{link}\n\n"
                "If you did not create this account you can ignore this message."
            ),
            kind="verify_email",
        )

    # -- flows -------------------------------------------------------------------------
    def sign_up(self, email: str, password: str, display_name: str | None) -> SignUpResult:
        _check_password(password)
        email = email.strip().lower()
        with service_session() as s:
            existing = s.execute(select(AuthUser).where(AuthUser.email == email)).scalar_one_or_none()
            if existing is not None:
                # Do not reveal whether the email exists; resend verification if unverified.
                if existing.email_confirmed_at is None and self.settings.require_email_verification:
                    self._send_verification(s, existing)
                return SignUpResult(user_id=None, requires_email_verification=True, session=None)
            user = AuthUser(
                email=email,
                encrypted_password=hash_password(password),
                raw_user_meta_data={"display_name": display_name} if display_name else {},
                email_confirmed_at=None if self.settings.require_email_verification else datetime.now(UTC),
            )
            s.add(user)
            s.flush()
            if self.settings.require_email_verification:
                self._send_verification(s, user)
                return SignUpResult(user_id=user.id, requires_email_verification=True, session=None)
            return SignUpResult(user_id=user.id, requires_email_verification=False, session=self._session_for(s, user))

    def sign_in(self, email: str, password: str) -> AuthSession:
        email = email.strip().lower()
        error: AppError | None = None
        result: AuthSession | None = None
        # Failure counters must be committed even though the request fails, so errors are
        # raised only after the transaction has been committed.
        with service_session() as s:
            user = s.execute(select(AuthUser).where(AuthUser.email == email).with_for_update()).scalar_one_or_none()
            now = datetime.now(UTC)
            if user is not None and user.locked_until and user.locked_until > now:
                error = RateLimited("Too many failed attempts. Try again later.", code="account_locked")
            elif user is None or not verify_password(password, user.encrypted_password):
                if user is not None:
                    user.failed_login_attempts += 1
                    if user.failed_login_attempts >= MAX_FAILED_LOGINS:
                        user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                        user.failed_login_attempts = 0
                error = UnauthorizedError("Incorrect email or password.", code="invalid_credentials")
            elif self.settings.require_email_verification and user.email_confirmed_at is None:
                error = AppError("Please verify your email address before signing in.", code="email_not_verified", status_code=403)
            else:
                user.failed_login_attempts = 0
                user.locked_until = None
                user.last_sign_in_at = now
                result = self._session_for(s, user)
        if error is not None:
            raise error
        assert result is not None
        return result

    def refresh(self, refresh_token: str) -> AuthSession:
        with service_session() as s:
            token = self._consume(s, refresh_token, "refresh")
            user = s.get(AuthUser, token.user_id)
            if user is None:
                raise UnauthorizedError("Session expired.", code="invalid_token")
            return self._session_for(s, user)

    def sign_out(self, access_token: str | None, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        with service_session() as s:
            s.execute(
                update(LocalToken)
                .where(LocalToken.token_hash == _hash_token(refresh_token), LocalToken.used_at.is_(None))
                .values(used_at=datetime.now(UTC))
            )

    def request_password_reset(self, email: str) -> None:
        email = email.strip().lower()
        with service_session() as s:
            user = s.execute(select(AuthUser).where(AuthUser.email == email)).scalar_one_or_none()
            if user is None:
                return  # never reveal account existence
            raw = self._new_one_time_token(s, user.id, "reset_password", timedelta(hours=1))
            link = f"{self.settings.app_url}/reset-password?token={raw}"
            send_email(
                to=user.email,
                subject="Reset your HealthLens AI password",
                body=f"Open this link within 1 hour to choose a new password:\n{link}\n\n"
                "If you did not request this, you can ignore this message.",
                kind="reset_password",
            )

    def reset_password(self, *, token: str | None, access_token: str | None, new_password: str) -> None:
        _check_password(new_password)
        with service_session() as s:
            if token:
                record = self._consume(s, token, "reset_password")
                user_id = record.user_id
            elif access_token:
                user_id = self.verify_access_token(access_token).user_id
            else:
                raise UnauthorizedError("Reset link is missing.", code="invalid_token")
            user = s.get(AuthUser, user_id)
            if user is None:
                raise UnauthorizedError("Reset link is invalid.", code="invalid_token")
            user.encrypted_password = hash_password(new_password)
            user.failed_login_attempts = 0
            user.locked_until = None
            if user.email_confirmed_at is None:
                user.email_confirmed_at = datetime.now(UTC)  # possession of the inbox is proven
            # Revoke all existing sessions.
            s.execute(
                update(LocalToken)
                .where(LocalToken.user_id == user.id, LocalToken.purpose == "refresh", LocalToken.used_at.is_(None))
                .values(used_at=datetime.now(UTC))
            )

    def verify_email(self, token: str) -> AuthSession | None:
        with service_session() as s:
            record = self._consume(s, token, "verify_email")
            user = s.get(AuthUser, record.user_id)
            if user is None:
                raise UnauthorizedError("Verification link is invalid.", code="invalid_token")
            user.email_confirmed_at = user.email_confirmed_at or datetime.now(UTC)
            return self._session_for(s, user)

    def resend_verification(self, email: str) -> None:
        with service_session() as s:
            user = s.execute(select(AuthUser).where(AuthUser.email == email.strip().lower())).scalar_one_or_none()
            if user is not None and user.email_confirmed_at is None:
                self._send_verification(s, user)

    def verify_access_token(self, token: str) -> TokenClaims:
        try:
            claims = jwt.decode(token, self._secret, algorithms=["HS256"], audience="authenticated", issuer=self.issuer)
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Session expired.", code="token_expired") from exc
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid session.", code="invalid_token") from exc
        return TokenClaims(
            user_id=uuid.UUID(claims["sub"]),
            email=claims.get("email"),
            role=claims.get("role", "authenticated"),
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
        )

    def delete_user(self, user_id: uuid.UUID) -> None:
        with service_session() as s:
            user = s.get(AuthUser, user_id)
            if user is not None:
                s.delete(user)

    def oauth_authorize_url(self, provider: str) -> str:
        raise ConfigurationMissing(
            "Social sign-in requires AUTH_PROVIDER=supabase with the provider enabled.",
            code="oauth_not_configured",
        )


# ---------------------------------------------------------------------------------------
# Supabase provider
# ---------------------------------------------------------------------------------------
def _is_jwt(key: str) -> bool:
    # Legacy anon/service_role keys are JWTs ("eyJ..."); new sb_publishable_/sb_secret_ keys are
    # not, and Supabase rejects them in the Authorization header (they belong in `apikey` only).
    return key.startswith("eyJ")


def supabase_key_headers(key: str) -> dict[str, str]:
    headers = {"apikey": key}
    if _is_jwt(key):
        headers["Authorization"] = f"Bearer {key}"
    return headers


class SupabaseAuthProvider:
    name = "supabase"

    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_url or not settings.supabase_anon_key:
            raise ConfigurationMissing("Supabase Auth is not configured.")
        self.settings = settings
        self.base = settings.supabase_url.rstrip("/") + "/auth/v1"
        self.anon = settings.supabase_anon_key.get_secret_value()
        self._client = httpx.Client(timeout=15.0)
        self._jwks: jwt.PyJWKClient | None = None
        if not settings.supabase_jwt_secret:
            self._jwks = jwt.PyJWKClient(f"{self.base}/.well-known/jwks.json", cache_keys=True)

    def _headers(self, bearer: str | None = None) -> dict[str, str]:
        headers = {"apikey": self.anon, "Content-Type": "application/json"}
        auth = bearer or (self.anon if _is_jwt(self.anon) else None)
        if auth:
            headers["Authorization"] = f"Bearer {auth}"
        return headers

    def _request(self, method: str, path: str, *, bearer: str | None = None, **kwargs: Any) -> httpx.Response:
        try:
            resp = self._client.request(method, f"{self.base}{path}", headers=self._headers(bearer), **kwargs)
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Authentication service is unreachable.", code="auth_unavailable") from exc
        if resp.status_code == 429:
            raise RateLimited("Too many attempts. Please wait and try again.")
        if resp.status_code >= 500:
            raise ServiceUnavailable("Authentication service error.", code="auth_unavailable")
        return resp

    @staticmethod
    def _error_code(resp: httpx.Response) -> str:
        try:
            body = resp.json()
        except ValueError:
            return "unknown"
        return str(body.get("error_code") or body.get("code") or body.get("error") or "unknown")

    def _session(self, body: dict[str, Any]) -> AuthSession:
        user = body.get("user") or {}
        return AuthSession(
            access_token=body["access_token"],
            refresh_token=body["refresh_token"],
            expires_in=int(body.get("expires_in", 3600)),
            user_id=uuid.UUID(user["id"]),
            email=user.get("email", ""),
        )

    def sign_up(self, email: str, password: str, display_name: str | None) -> SignUpResult:
        _check_password(password)
        resp = self._request(
            "POST",
            "/signup",
            params={"redirect_to": f"{self.settings.app_url}/auth/callback"},
            json={"email": email, "password": password, "data": {"display_name": display_name}},
        )
        if resp.status_code in (400, 422):
            code = self._error_code(resp)
            if code in ("user_already_exists", "email_exists"):
                return SignUpResult(user_id=None, requires_email_verification=True, session=None)
            if code == "weak_password":
                raise ValidationFailed("Password does not meet requirements.", code="weak_password")
            raise ValidationFailed("Registration could not be completed.", code="signup_failed")
        body = resp.json()
        if body.get("access_token"):
            s = self._session(body)
            return SignUpResult(user_id=s.user_id, requires_email_verification=False, session=s)
        user_id = body.get("id") or (body.get("user") or {}).get("id")
        return SignUpResult(user_id=uuid.UUID(user_id) if user_id else None, requires_email_verification=True, session=None)

    def sign_in(self, email: str, password: str) -> AuthSession:
        resp = self._request("POST", "/token", params={"grant_type": "password"}, json={"email": email, "password": password})
        if resp.status_code != 200:
            if self._error_code(resp) == "email_not_confirmed":
                raise AppError("Please verify your email address before signing in.", code="email_not_verified", status_code=403)
            raise UnauthorizedError("Incorrect email or password.", code="invalid_credentials")
        return self._session(resp.json())

    def refresh(self, refresh_token: str) -> AuthSession:
        resp = self._request("POST", "/token", params={"grant_type": "refresh_token"}, json={"refresh_token": refresh_token})
        if resp.status_code != 200:
            raise UnauthorizedError("Session expired.", code="invalid_token")
        return self._session(resp.json())

    def sign_out(self, access_token: str | None, refresh_token: str | None) -> None:
        if access_token:
            self._request("POST", "/logout", bearer=access_token, params={"scope": "local"})

    def request_password_reset(self, email: str) -> None:
        self._request(
            "POST", "/recover", params={"redirect_to": f"{self.settings.app_url}/auth/callback?next=/reset-password"}, json={"email": email}
        )

    def reset_password(self, *, token: str | None, access_token: str | None, new_password: str) -> None:
        _check_password(new_password)
        if not access_token:
            raise UnauthorizedError("Open the reset link from your email first.", code="invalid_token")
        resp = self._request("PUT", "/user", bearer=access_token, json={"password": new_password})
        if resp.status_code != 200:
            raise ValidationFailed("Password could not be updated.", code="reset_failed")

    def verify_email(self, token: str) -> AuthSession | None:
        # Supabase verifies via its own link and redirects to /auth/callback with a session.
        return None

    def resend_verification(self, email: str) -> None:
        self._request("POST", "/resend", json={"type": "signup", "email": email})

    def verify_access_token(self, token: str) -> TokenClaims:
        try:
            if self.settings.supabase_jwt_secret:
                claims = jwt.decode(
                    token,
                    self.settings.supabase_jwt_secret.get_secret_value(),
                    algorithms=["HS256"],
                    audience="authenticated",
                )
            else:
                assert self._jwks is not None
                key = self._jwks.get_signing_key_from_jwt(token)
                claims = jwt.decode(token, key.key, algorithms=["ES256", "RS256"], audience="authenticated")
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Session expired.", code="token_expired") from exc
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid session.", code="invalid_token") from exc
        if claims.get("role") != "authenticated":
            raise UnauthorizedError("Invalid session.", code="invalid_token")
        return TokenClaims(
            user_id=uuid.UUID(claims["sub"]),
            email=claims.get("email"),
            role="authenticated",
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
        )

    def delete_user(self, user_id: uuid.UUID) -> None:
        if not self.settings.supabase_service_role_key:
            raise ConfigurationMissing("Account deletion requires SUPABASE_SERVICE_ROLE_KEY.")
        key = self.settings.supabase_service_role_key.get_secret_value()
        try:
            resp = self._client.delete(
                f"{self.base}/admin/users/{user_id}",
                headers=supabase_key_headers(key),
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailable("Authentication service is unreachable.") from exc
        if resp.status_code not in (200, 204, 404):
            raise ServiceUnavailable("Account could not be deleted at the authentication service.")

    def oauth_authorize_url(self, provider: str) -> str:
        if provider != "google" or not self.settings.google_oauth_enabled:
            raise ConfigurationMissing("This sign-in provider is not enabled.", code="oauth_not_configured")
        redirect = f"{self.settings.app_url}/auth/callback"
        return f"{self.base}/authorize?" + urlencode({"provider": "google", "redirect_to": redirect})


@lru_cache(maxsize=1)
def get_auth_provider() -> AuthProvider:
    settings = get_settings()
    if settings.auth_provider == "supabase":
        return SupabaseAuthProvider(settings)
    return LocalAuthProvider(settings)


def reset_auth_provider() -> None:
    get_auth_provider.cache_clear()


__all__ = [
    "AuthProvider",
    "AuthSession",
    "ConflictError",
    "LocalAuthProvider",
    "SignUpResult",
    "SupabaseAuthProvider",
    "TokenClaims",
    "get_auth_provider",
]
