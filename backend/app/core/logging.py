"""Structured JSON logging with sensitive-data redaction.

Medical content must never reach application logs. Log calls should pass identifiers and
counts only; as a second line of defence, the formatter redacts known sensitive keys and
patterns (emails, bearer tokens, phone numbers, long free text).
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

correlation_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("correlation_id", default=None)

SENSITIVE_KEYS = {
    "password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "cookie",
    "api_key",
    "secret",
    "text",
    "content",
    "raw_text",
    "report_text",
    "value",
    "email",
    "phone",
    "address",
    "name",
    "lat",
    "lng",
    "latitude",
    "longitude",
}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")
_MAX_STRING = 300


def redact_string(value: str) -> str:
    value = _BEARER_RE.sub("Bearer [REDACTED]", value)
    value = _JWT_RE.sub("[REDACTED_JWT]", value)
    value = _EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    value = _PHONE_RE.sub("[REDACTED_PHONE]", value)
    if len(value) > _MAX_STRING:
        value = value[:_MAX_STRING] + "…[truncated]"
    return value


def redact(obj: Any, depth: int = 0) -> Any:
    if depth > 5:
        return "[nested]"
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for key, val in obj.items():
            if str(key).lower() in SENSITIVE_KEYS:
                out[key] = "[REDACTED]"
            else:
                out[key] = redact(val, depth + 1)
        return out
    if isinstance(obj, list | tuple):
        return [redact(v, depth + 1) for v in list(obj)[:50]]
    if isinstance(obj, str):
        return redact_string(obj)
    return obj


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_string(record.getMessage()),
        }
        cid = correlation_id_var.get()
        if cid:
            payload["correlation_id"] = cid
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(redact(extra))
        if record.exc_info:
            # Exception type only; tracebacks can contain user data in local variables' reprs.
            exc_type = record.exc_info[0]
            payload["exc_type"] = exc_type.__name__ if exc_type else None
            payload["exc_msg"] = redact_string(str(record.exc_info[1]))[:200]
        return json.dumps(payload, default=str)


class StructuredLogger(logging.LoggerAdapter):  # type: ignore[type-arg]
    def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
        extra_fields = kwargs.pop("fields", None)
        if extra_fields:
            kwargs.setdefault("extra", {})["extra_fields"] = extra_fields
        return msg, kwargs


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())
    # Third-party loggers that may echo request bodies or URLs with secrets.
    for noisy in ("httpx", "httpx2", "httpcore", "urllib3", "sentence_transformers", "transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> StructuredLogger:
    return StructuredLogger(logging.getLogger(name), {})
