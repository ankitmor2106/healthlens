"""Minimal, transactional SQL migration runner.

Usage:
    python -m app.core.migrate                # auto-detect target (local vs Supabase)
    python -m app.core.migrate --target local
    python -m app.core.migrate --check        # exit 1 if migrations are pending

Migrations in ``database/migrations/*.sql`` are applied once, in order, each inside its own
transaction, and recorded in ``public.schema_migrations`` with a checksum. ``local/*.sql``
files are applied first for plain PostgreSQL only. Policy files in ``database/policies`` are
idempotent and re-applied on every run (``supabase_*.sql`` only on Supabase).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import psycopg

from app.core.config import REPO_ROOT, get_settings

MIGRATIONS_DIR = REPO_ROOT / "database" / "migrations"
POLICIES_DIR = REPO_ROOT / "database" / "policies"


def _dsn() -> str:
    return get_settings().sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


def detect_target(conn: psycopg.Connection) -> str:
    row = conn.execute("select exists(select 1 from information_schema.schemata where schema_name = 'storage')").fetchone()
    return "supabase" if row and row[0] else "local"


def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pending_migrations(conn: psycopg.Connection, target: str) -> list[Path]:
    conn.execute(
        """create table if not exists public.schema_migrations (
             filename text primary key,
             checksum text not null,
             applied_at timestamptz not null default now())"""
    )
    applied = {r[0]: r[1] for r in conn.execute("select filename, checksum from public.schema_migrations")}
    files: list[Path] = []
    if target == "local":
        files += sorted((MIGRATIONS_DIR / "local").glob("*.sql"))
    files += sorted(MIGRATIONS_DIR.glob("*.sql"))
    pending: list[Path] = []
    for f in files:
        key = f.relative_to(MIGRATIONS_DIR).as_posix()
        if key in applied:
            if applied[key] != _checksum(f):
                raise SystemExit(f"Checksum mismatch for applied migration {key}; create a new migration instead")
            continue
        pending.append(f)
    return pending


def run(target: str | None = None, check: bool = False, verbose: bool = True) -> int:
    with psycopg.connect(_dsn(), autocommit=True) as conn:
        target = target or detect_target(conn)
        pending = pending_migrations(conn, target)
        if check:
            for f in pending:
                print(f"pending: {f.name}")
            return 1 if pending else 0
        for f in pending:
            key = f.relative_to(MIGRATIONS_DIR).as_posix()
            with conn.transaction():
                conn.execute(f.read_text())  # type: ignore[arg-type]
                conn.execute(
                    "insert into public.schema_migrations (filename, checksum) values (%s, %s)",
                    (key, _checksum(f)),
                )
            if verbose:
                print(f"applied migration {key}")
        for policy in sorted(POLICIES_DIR.glob("*.sql")):
            if policy.name.startswith("supabase_") and target != "supabase":
                continue
            with conn.transaction():
                conn.execute(policy.read_text())  # type: ignore[arg-type]
            if verbose:
                print(f"applied policy {policy.name}")
        if verbose:
            print(f"database up to date (target={target})")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["local", "supabase"], default=None)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.exit(run(args.target, args.check))


if __name__ == "__main__":
    main()
