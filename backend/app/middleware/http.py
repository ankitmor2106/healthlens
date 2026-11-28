"""HTTP middleware: correlation IDs, security headers, rate limiting and body-size limits."""

from __future__ import annotations

import hashlib
import re
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.errors import error_body
from app.core.logging import correlation_id_var, get_logger

log = get_logger("http")
_CID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        incoming = request.headers.get("x-correlation-id", "")
        cid = incoming if _CID_RE.match(incoming) else uuid.uuid4().hex
        token = correlation_id_var.set(cid)
        request.state.correlation_id = cid
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            correlation_id_var.reset(token)
        response.headers["X-Correlation-ID"] = cid
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        log.info(
            "request",
            fields={
                "method": request.method,
                # Path templates only (no query strings, which may contain tokens).
                "path": request.scope.get("route").path if request.scope.get("route") else "unmatched",
                "status": response.status_code,
                "duration_ms": duration_ms,
                "correlation_id": cid,
            },
        )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if request.url.path.startswith("/docs") or request.url.path.startswith("/redoc"):
            h.setdefault(
                "Content-Security-Policy",
                "default-src 'self' cdn.jsdelivr.net; img-src 'self' data: fastapi.tiangolo.com; style-src 'self' 'unsafe-inline' cdn.jsdelivr.net; script-src 'self' 'unsafe-inline' cdn.jsdelivr.net",
            )
        else:
            h.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        if get_settings().cookie_secure:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


class _Window:
    __slots__ = ("count", "reset_at")

    def __init__(self, reset_at: float) -> None:
        self.count = 0
        self.reset_at = reset_at


class RateLimiter:
    """Fixed-window in-memory limiter. Single-instance only; use a shared store when scaling out."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[str, _Window] = defaultdict(lambda: _Window(0))

    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.time()
        with self._lock:
            w = self._windows[key]
            if w.reset_at <= now:
                w.count = 0
                w.reset_at = now + window_seconds
            w.count += 1
            retry_after = int(w.reset_at - now) + 1
            if len(self._windows) > 50_000:
                for k in [k for k, v in self._windows.items() if v.reset_at <= now]:
                    del self._windows[k]
            return w.count <= limit, retry_after

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()


rate_limiter = RateLimiter()


def _client_key(request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        settings = get_settings()
        path = request.url.path
        if not settings.rate_limit_enabled or not path.startswith("/api/") or request.method == "OPTIONS":
            return await call_next(request)
        client = _client_key(request)
        if path.startswith("/api/v1/auth/") and request.method == "POST":
            bucket, limit, window = "auth", settings.rate_limit_auth_per_minute, 60
        elif path == "/api/v1/reports" and request.method == "POST":
            bucket, limit, window = "upload", settings.rate_limit_upload_per_hour, 3600
        elif path.startswith("/api/v1/medical-care/"):
            bucket, limit, window = "care", settings.rate_limit_care_per_minute, 60
        else:
            bucket, limit, window = "default", settings.rate_limit_default_per_minute, 60
        allowed, retry_after = rate_limiter.hit(f"{bucket}:{client}", limit, window)
        if not allowed:
            cid = getattr(request.state, "correlation_id", None)
            return JSONResponse(
                error_body("rate_limited", "Too many requests. Please wait a moment and try again.", cid),
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests whose declared body exceeds the upload limit (+ multipart overhead)."""

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        limit = get_settings().max_upload_bytes + 512 * 1024
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            cid = getattr(request.state, "correlation_id", None)
            return JSONResponse(error_body("file_too_large", "The file is larger than the 10 MB limit.", cid), status_code=413)
        return await call_next(request)
