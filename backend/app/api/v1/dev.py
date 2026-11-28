"""Development-only helpers (mounted only when APP_ENV is development or test)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query

from app.core.config import get_settings

router = APIRouter(prefix="/dev", tags=["dev"], include_in_schema=False)


@router.get("/mailbox")
def mailbox(to: str | None = Query(None), limit: int = Query(5, le=50)) -> list[dict[str, Any]]:
    """Read the local dev mailbox (verification / reset emails when SMTP is not configured)."""
    box = get_settings().dev_mailbox_dir
    if not box.exists():
        return []
    items = []
    for f in sorted(box.glob("*.json"), reverse=True):
        msg = json.loads(f.read_text())
        if to and msg["to"].lower() != to.lower():
            continue
        items.append(msg)
        if len(items) >= limit:
            break
    return items
