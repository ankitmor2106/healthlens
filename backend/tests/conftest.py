"""Test configuration.

Tests run against a separate PostgreSQL database (``TEST_DATABASE_URL``, default
``postgresql://localhost:5432/healthlens_test``) with the deterministic hashing embedder and no
reranker so that no model downloads are needed. The knowledge base is seeded from the committed
snapshots in ``knowledge_base/seed_data/snapshots``.
"""

from __future__ import annotations

import os
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(os.environ.get("TEST_TMP_DIR", ROOT / ".data" / "test"))

os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql://localhost:5432/healthlens_test"),
    "EMBEDDING_BACKEND": "hashing",
    "EMBEDDING_MODEL": "hashing-384",
    "RERANKER_ENABLED": "false",
    "AI_PROVIDER": "extractive",
    "AUTH_PROVIDER": "local",
    "STORAGE_BACKEND": "local",
    "LOCAL_STORAGE_DIR": str(TMP / "storage"),
    "DEV_MAILBOX_DIR": str(TMP / "mailbox"),
    "STORAGE_ENCRYPTION_KEY": "x3Gm2bXgS1Y8yW4qR0c3iZ7m6T9vK2pL5nD8fJ1hQ4E=",
    "RATE_LIMIT_ENABLED": "false",
    "EMBEDDED_WORKER": "false",
    "ORCHESTRATOR": "worker",
    "INTERNAL_WEBHOOK_SECRET": "test-internal-secret-0123456789",
    "OCR_PRIMARY_ENGINE": "tesseract",
    "DEMO_MODE": "true",
})
sys.path.insert(0, str(ROOT / "evaluation"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402

_seeded = False


def _ensure_database() -> None:
    import psycopg

    url = get_settings().sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")
    base, name = url.rsplit("/", 1)
    with psycopg.connect(f"{base}/postgres", autocommit=True) as conn:
        exists = conn.execute("select 1 from pg_database where datname = %s", (name,)).fetchone()
        if not exists:
            conn.execute(f'create database "{name}"')


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    global _seeded
    _ensure_database()
    from app.core.migrate import run

    run(target="local", verbose=False)
    if not _seeded:
        from app.medical_rag.ingestion import ingest_all

        ingest_all(from_snapshot=True, trigger="seed")
        from app.services.rules_sync import sync_rules

        sync_rules()
        _seeded = True


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture()
def client(app) -> TestClient:  # type: ignore[no-untyped-def]
    with TestClient(app) as c:
        yield c


def register_and_login(client: TestClient, email: str | None = None, password: str = "Test-passw0rd-1") -> dict[str, str]:
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "display_name": "Test", "accept_terms": True, "accept_privacy": True,
        "acknowledge_research_prototype": True,
    })
    assert r.status_code == 201, r.text
    mail = client.get("/dev/mailbox", params={"to": email}).json()
    token = re.search(r"token=([\w-]+)", mail[0]["body"]).group(1)  # type: ignore[union-attr]
    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200, r.text
    return {"email": email, "password": password, "csrf": client.cookies.get("hl_csrf") or "", "user_id": r.json()["user"]["id"]}


@pytest.fixture()
def user_client(app):  # type: ignore[no-untyped-def]
    with TestClient(app) as c:
        info = register_and_login(c)
        c.headers.update({"X-CSRF-Token": info["csrf"]})
        c.info = info  # type: ignore[attr-defined]
        yield c


@pytest.fixture(scope="session")
def synth_dir() -> Path:
    d = TMP / "synthetic"
    d.mkdir(parents=True, exist_ok=True)
    return d
