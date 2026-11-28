"""Transactional email (local auth provider).

Uses SMTP when configured. In development/test without SMTP, messages are written to a
local dev mailbox directory (never in production, where missing SMTP is a configuration
error for the local provider).
"""

from __future__ import annotations

import json
import smtplib
import ssl
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.errors import ConfigurationMissing, ServiceUnavailable
from app.core.logging import get_logger

log = get_logger(__name__)


def send_email(*, to: str, subject: str, body: str, kind: str) -> None:
    settings = get_settings()
    if settings.smtp_host:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_username and settings.smtp_password:
                    smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
                smtp.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            log.error("smtp send failed", fields={"kind": kind})
            raise ServiceUnavailable("Email could not be sent. Please try again later.") from exc
        return
    if settings.is_production:
        raise ConfigurationMissing("Email delivery is not configured (SMTP_HOST).")
    mailbox = settings.dev_mailbox_dir
    mailbox.mkdir(parents=True, exist_ok=True)
    record = {
        "id": str(uuid.uuid4()),
        "to": to,
        "subject": subject,
        "body": body,
        "kind": kind,
        "created_at": datetime.now(UTC).isoformat(),
    }
    (mailbox / f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%f')}-{kind}.json").write_text(json.dumps(record))
    log.info("dev mailbox message written", fields={"kind": kind})
