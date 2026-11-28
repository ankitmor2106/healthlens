"""HMAC authentication for internal service calls (n8n ↔ backend).

Requests carry ``X-HealthLens-Timestamp`` and ``X-HealthLens-Signature`` headers where the
signature is ``hex(HMAC_SHA256(secret, f"{timestamp}.{method}.{path}.{sha256(body)}"))``.
A static bearer secret is also accepted (``Authorization: Bearer <INTERNAL_WEBHOOK_SECRET>``)
because n8n's HTTP Request node can send it without custom code; deployments should keep
n8n and the backend on a private network either way.
"""

from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import ConfigurationMissing, UnauthorizedError


def sign(secret: str, timestamp: str, method: str, path: str, body: bytes) -> str:
    digest = hashlib.sha256(body).hexdigest()
    message = f"{timestamp}.{method.upper()}.{path}.{digest}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def signed_headers(method: str, path: str, body: bytes) -> dict[str, str]:
    settings = get_settings()
    if not settings.internal_webhook_secret:
        raise ConfigurationMissing("INTERNAL_WEBHOOK_SECRET is not configured.")
    ts = str(int(time.time()))
    return {
        "X-HealthLens-Timestamp": ts,
        "X-HealthLens-Signature": sign(settings.internal_webhook_secret.get_secret_value(), ts, method, path, body),
    }


async def require_internal(request: Request) -> None:
    settings = get_settings()
    if not settings.internal_webhook_secret:
        raise ConfigurationMissing("Internal endpoints are disabled: INTERNAL_WEBHOOK_SECRET is not set.")
    secret = settings.internal_webhook_secret.get_secret_value()
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and hmac.compare_digest(auth[7:].strip(), secret):
        request.state.actor = "n8n"
        return
    ts = request.headers.get("x-healthlens-timestamp")
    sig = request.headers.get("x-healthlens-signature")
    if not ts or not sig or not ts.isdigit():
        raise UnauthorizedError("Internal authentication required.", code="internal_auth_required")
    if abs(time.time() - int(ts)) > settings.internal_signature_max_skew_seconds:
        raise UnauthorizedError("Stale internal request.", code="internal_auth_stale")
    body = await request.body()
    expected = sign(secret, ts, request.method, request.url.path, body)
    if not hmac.compare_digest(expected, sig):
        raise UnauthorizedError("Invalid internal signature.", code="internal_auth_invalid")
    request.state.actor = "n8n"
