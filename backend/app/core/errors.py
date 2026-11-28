"""Application error types and sanitized error responses."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """An error that is safe to show to end users.

    ``code`` is a stable machine-readable identifier; ``message`` must never contain medical
    content, secrets or provider responses.
    """

    status_code: int = 400
    code: str = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class ValidationFailed(AppError):
    status_code = 422
    code = "validation_failed"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


class ServiceUnavailable(AppError):
    status_code = 503
    code = "service_unavailable"


class ConfigurationMissing(AppError):
    status_code = 503
    code = "configuration_missing"


class TransientProcessingError(Exception):
    """A processing failure that may succeed on retry (network, provider 5xx/429)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class PermanentProcessingError(Exception):
    """A processing failure that will not succeed on retry (corrupt file, unsupported)."""

    def __init__(self, code: str, user_message: str) -> None:
        super().__init__(code)
        self.code = code
        self.user_message = user_message


def error_body(code: str, message: str, correlation_id: str | None, **details: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    if correlation_id:
        body["error"]["correlation_id"] = correlation_id
    return body
