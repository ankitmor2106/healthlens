"""Database engine and session management.

Two kinds of sessions exist:

* ``user_session(user_id)`` — used for every request made on behalf of an end user. The
  transaction switches to the ``authenticated`` role and sets ``request.jwt.claims`` so that
  PostgreSQL Row Level Security enforces ownership even if application code had a bug.
* ``service_session()`` — used by the processing worker, internal n8n endpoints, the
  knowledge-ingestion pipeline and administrative functions. It runs as the database owner
  (bypasses RLS) and code using it must always filter by owner explicitly.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.sqlalchemy_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"application_name": "healthlens-backend", "connect_timeout": 10},
    )


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


def reset_engine() -> None:
    try:
        get_engine().dispose()
    except Exception:  # noqa: BLE001, S110 - best effort during tests
        pass
    get_engine.cache_clear()
    _session_factory.cache_clear()


@contextmanager
def service_session() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def user_session(user_id: uuid.UUID) -> Iterator[Session]:
    session = _session_factory()()
    try:
        if get_settings().db_enforce_rls:
            claims = json.dumps({"sub": str(user_id), "role": "authenticated"})
            session.execute(text("set local role authenticated"))
            session.execute(text("select set_config('request.jwt.claims', :claims, true)"), {"claims": claims})
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database() -> bool:
    with get_engine().connect() as conn:
        conn.execute(text("select 1"))
    return True
