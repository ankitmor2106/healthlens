import json
import time
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app.core.db import service_session, user_session
from app.models.tables import AuthUser, MedicalDocument, Profile, Report
from app.security.internal import sign
from tests.conftest import register_and_login


def _make_report(user_id: uuid.UUID) -> uuid.UUID:
    rid = uuid.uuid4()
    with service_session() as s:
        s.add(Report(id=rid, user_id=user_id, display_name="r.pdf", storage_path=f"{user_id}/{rid}/x.pdf", mime_type="application/pdf",
                     file_size_bytes=10, sha256=uuid.uuid4().hex + uuid.uuid4().hex))
    return rid


def _user(email_prefix: str) -> uuid.UUID:
    with service_session() as s:
        u = AuthUser(email=f"{email_prefix}-{uuid.uuid4().hex[:6]}@example.com")
        s.add(u)
        s.flush()
        s.add(Profile(id=u.id))
        return u.id


def test_row_level_security_isolates_users():
    a, b = _user("rls-a"), _user("rls-b")
    ra = _make_report(a)
    with user_session(b) as s:
        assert s.execute(select(Report).where(Report.id == ra)).scalar_one_or_none() is None
        assert s.execute(text("select count(*) from reports")).scalar() == 0 or \
            s.execute(text("select count(*) from reports where user_id <> :b"), {"b": str(b)}).scalar() == 0
        # Updates/deletes of another user's rows affect nothing.
        assert s.execute(text("update reports set display_name='x' where id=:id"), {"id": str(ra)}).rowcount == 0
        assert s.execute(text("delete from reports where id=:id"), {"id": str(ra)}).rowcount == 0
    with user_session(a) as s:
        assert s.execute(select(Report).where(Report.id == ra)).scalar_one() is not None


def test_users_cannot_insert_rows_for_others_or_escalate_role():
    a, b = _user("rls-c"), _user("rls-d")
    with pytest.raises(ProgrammingError), user_session(b) as s:
        s.execute(text("insert into reports (user_id, display_name, storage_path, mime_type, file_size_bytes, sha256) "
                       "values (:u, 'x', 'p', 'application/pdf', 1, repeat('a', 64))"), {"u": str(a)})
    with pytest.raises(ProgrammingError), user_session(b) as s:
        s.execute(text("update profiles set role='admin' where id=:id"), {"id": str(b)})


def test_restricted_tables_not_readable_by_users():
    a = _user("rls-e")
    with pytest.raises(ProgrammingError), user_session(a) as s:
        s.execute(select(MedicalDocument).limit(1)).all()
    with pytest.raises(ProgrammingError), user_session(a) as s:
        s.execute(text("select * from audit_events limit 1")).all()


def test_auth_required_and_csrf(client):
    assert client.get("/api/v1/reports").status_code == 401
    register_and_login(client)
    assert client.get("/api/v1/reports").status_code == 200
    r = client.patch("/api/v1/profile", json={"display_name": "x"})  # no CSRF header
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"


def test_login_lockout_and_no_enumeration(client):
    info = register_and_login(client)
    client.cookies.clear()
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"email": info["email"], "password": "wrong-passw0rd"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": info["email"], "password": info["password"]})
    assert r.status_code == 429 and r.json()["error"]["code"] == "account_locked"
    r1 = client.post("/api/v1/auth/register", json={"email": info["email"], "password": "Another-passw0rd", "accept_terms": True,
                                                     "accept_privacy": True, "acknowledge_research_prototype": True})
    assert r1.status_code == 201 and r1.json()["requires_email_verification"] is True
    assert client.post("/api/v1/auth/forgot-password", json={"email": "nobody-here@example.com"}).status_code == 202


def test_weak_password_rejected(client):
    r = client.post("/api/v1/auth/register", json={"email": f"weak-{uuid.uuid4().hex[:5]}@example.com", "password": "password123",
                                                    "accept_terms": True, "accept_privacy": True, "acknowledge_research_prototype": True})
    assert r.status_code == 422


def test_password_reset_flow(client):
    info = register_and_login(client)
    client.post("/api/v1/auth/forgot-password", json={"email": info["email"]})
    import re

    mail = next(m for m in client.get("/dev/mailbox", params={"to": info["email"]}).json() if m["kind"] == "reset_password")
    token = re.search(r"token=([\w-]+)", mail["body"]).group(1)
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": "New-passw0rd-77"}).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "password": "New-passw0rd-78"}).status_code == 401  # single use
    assert client.post("/api/v1/auth/login", json={"email": info["email"], "password": "New-passw0rd-77"}).status_code == 200


def test_internal_endpoints_require_secret(client):
    jid = uuid.uuid4()
    assert client.get(f"/internal/v1/jobs/{jid}").status_code == 401
    assert client.get(f"/internal/v1/jobs/{jid}", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get(f"/internal/v1/jobs/{jid}", headers={"Authorization": "Bearer test-internal-secret-0123456789"}).status_code == 404
    body = json.dumps({"error_code": "x"}).encode()
    ts = str(int(time.time()))
    path = f"/internal/v1/jobs/{jid}/fail"
    good = sign("test-internal-secret-0123456789", ts, "POST", path, body)
    r = client.post(path, content=body, headers={"X-HealthLens-Timestamp": ts, "X-HealthLens-Signature": good, "Content-Type": "application/json"})
    assert r.status_code == 200
    stale = str(int(time.time()) - 3600)
    bad = sign("test-internal-secret-0123456789", stale, "POST", path, body)
    r = client.post(path, content=body, headers={"X-HealthLens-Timestamp": stale, "X-HealthLens-Signature": bad, "Content-Type": "application/json"})
    assert r.status_code == 401


def test_security_headers_and_correlation_id(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers.get("X-Correlation-ID")
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404 and "traceback" not in r.text.lower()


def test_rate_limiting(client, monkeypatch):
    from app.core.config import get_settings
    from app.middleware.http import rate_limiter

    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 3)
    rate_limiter.reset()
    codes = [client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "nope-nope-1"}).status_code for _ in range(5)]
    assert codes[-1] == 429 and 401 in codes
    rate_limiter.reset()


def test_schema_mapping_matches_database():
    from app.models.tables import Base

    with service_session() as s:
        for table in Base.metadata.sorted_tables:
            schema = table.schema or "public"
            cols = {r[0] for r in s.execute(text(
                "select column_name from information_schema.columns where table_schema=:s and table_name=:t"),
                {"s": schema, "t": table.name})}
            missing = {c.name for c in table.columns} - cols
            assert not missing, f"{table.name}: {missing}"


def test_refresh_rotation_and_reuse_detection(client):
    from app.core.errors import UnauthorizedError
    from app.security.auth_providers import get_auth_provider

    info = register_and_login(client)
    # The HTTP endpoint rotates the cookie.
    old_cookie = client.cookies.get("hl_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert client.cookies.get("hl_refresh") != old_cookie
    provider = get_auth_provider()
    first = provider.sign_in(info["email"], info["password"])
    second = provider.refresh(first.refresh_token)
    assert second.refresh_token != first.refresh_token
    # Replaying the rotated token is detected and revokes the whole token family.
    with pytest.raises(UnauthorizedError):
        provider.refresh(first.refresh_token)
    with pytest.raises(UnauthorizedError):
        provider.refresh(second.refresh_token)
