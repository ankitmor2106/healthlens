"""Audit events (security-relevant actions only; never medical content).

Events are queued on the caller's session and written by a privileged connection only after
that session commits (``audit_events`` is not writable by the ``authenticated`` role, and an
event must not be recorded for an action that was rolled back).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.logging import correlation_id_var, get_logger, redact
from app.models.tables import AuditEvent

log = get_logger(__name__)

_ALLOWED_METADATA_KEYS = {
    "status", "stage", "error_code", "count", "orchestrator", "attempt", "mime_type", "pages", "size_bytes",
    "urgency", "generation_mode", "provider", "reason", "source_id", "action", "role", "language", "duplicate",
}
_PENDING = "pending_audit_events"


def record(
    session: Session,
    event_type: str,
    *,
    user_id: uuid.UUID | None,
    actor: str = "user",
    resource_type: str | None = None,
    resource_id: str | uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    safe = {k: v for k, v in (metadata or {}).items() if k in _ALLOWED_METADATA_KEYS}
    session.info.setdefault(_PENDING, []).append({
        "user_id": user_id, "actor_type": actor, "event_type": event_type, "resource_type": resource_type,
        "resource_id": str(resource_id) if resource_id else None, "correlation_id": correlation_id_var.get(),
        "metadata_": redact(safe),
    })


@event.listens_for(Session, "after_commit")
def _flush_audit(session: Session) -> None:
    events = session.info.pop(_PENDING, None)
    if not events:
        return
    from app.core.db import service_session

    try:
        with service_session() as s:
            for e in events:
                s.add(AuditEvent(**e))
    except Exception as exc:  # noqa: BLE001 - auditing must never break the user action
        log.error("audit write failed", fields={"error": type(exc).__name__, "count": len(events)})


@event.listens_for(Session, "after_rollback")
def _discard_audit(session: Session) -> None:
    session.info.pop(_PENDING, None)
