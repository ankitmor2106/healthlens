"""Interactive Supabase setup for HealthLens AI.

Run from the repo root:   make supabase-setup

Asks for the four values from your Supabase dashboard (secrets are typed hidden), checks
each one against your project, backs up .env, and writes the Supabase settings into it.
Nothing is printed or sent anywhere except to your own Supabase project.
"""

from __future__ import annotations

import getpass
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"

OK = "\033[32m✔\033[0m"
BAD = "\033[31m✘\033[0m"


def ask(prompt: str, secret: bool = False) -> str:
    while True:
        value = (getpass.getpass(prompt) if secret else input(prompt)).strip().strip('"').strip("'")
        if value:
            return value
        print("  (required — paste the value and press Enter)")


def get_project_url() -> tuple[str, str]:
    print("\n1) Project URL — Dashboard → Project Settings → Data API (or Connect), looks like https://abcd1234.supabase.co")
    while True:
        url = ask("   Project URL: ").rstrip("/")
        m = re.fullmatch(r"https://([a-z0-9]{20})\.supabase\.co", url)
        if m:
            return url, m.group(1)
        print(f"  {BAD} That doesn't look like https://<20-letter-ref>.supabase.co — copy it again (no /rest/v1 at the end).")


def get_key(label: str, prefixes: tuple[str, ...], where: str) -> str:
    print(f"\n{label} — {where}")
    while True:
        key = ask("   paste (hidden): ", secret=True)
        if key.startswith(prefixes):
            return key
        print(f"  {BAD} Expected a key starting with {' or '.join(prefixes)}. Did you copy the right one?")


def get_database_url(ref: str) -> str:
    print(
        "\n4) Database connection string — click 'Connect' at the top of the dashboard →\n"
        "   'Session pooler' → copy the URI. It looks like\n"
        f"   postgresql://postgres.{ref}:[YOUR-PASSWORD]@aws-0-<region>.pooler.supabase.com:5432/postgres"
    )
    while True:
        url = ask("   Connection string: ")
        if not url.startswith(("postgresql://", "postgres://")):
            print(f"  {BAD} Must start with postgresql:// — copy the URI tab, not the .NET/JDBC one.")
            continue
        host = urlsplit(url.replace("[YOUR-PASSWORD]", "x")).hostname or ""
        if host.startswith("db.") and host.endswith(".supabase.co"):
            print(f"  {BAD} That's the Direct connection (IPv6-only, usually fails at home). Pick 'Session pooler' instead.")
            continue
        if ":6543" in url:
            print(f"  {BAD} Port 6543 is the Transaction pooler. Use 'Session pooler' (port 5432).")
            continue
        if "[YOUR-PASSWORD]" in url:
            pw = ask("   Database password (the one you set when creating the project, hidden): ", secret=True)
            url = url.replace("[YOUR-PASSWORD]", quote(pw, safe=""))
        return url


def check_api(url: str, publishable: str, secret: str) -> bool:
    good = True
    try:
        r = httpx.get(f"{url}/auth/v1/settings", headers={"apikey": publishable}, timeout=15)
        print(f"  {OK if r.status_code == 200 else BAD} Auth API with publishable key (HTTP {r.status_code})")
        good &= r.status_code == 200
        r = httpx.get(f"{url}/storage/v1/bucket", headers={"apikey": secret}, timeout=15)
        print(f"  {OK if r.status_code == 200 else BAD} Storage API with secret key (HTTP {r.status_code})")
        good &= r.status_code == 200
    except httpx.HTTPError as exc:
        print(f"  {BAD} Could not reach {url}: {exc}")
        return False
    return good


def check_db(dsn: str) -> bool:
    try:
        with psycopg.connect(dsn, connect_timeout=15) as conn:
            version = conn.execute("show server_version").fetchone()[0]  # type: ignore[index]
            storage = conn.execute(
                "select exists(select 1 from information_schema.schemata where schema_name='storage')"
            ).fetchone()[0]  # type: ignore[index]
            can_role = conn.execute("select pg_has_role(current_user, 'authenticated', 'member')").fetchone()[0]  # type: ignore[index]
        print(f"  {OK} Database reachable (Postgres {version})")
        print(f"  {OK if storage else BAD} Supabase storage schema present")
        print(f"  {OK if can_role else BAD} Connected user can switch to 'authenticated' role (needed for RLS)")
        return bool(storage and can_role)
    except psycopg.OperationalError as exc:
        msg = str(exc).splitlines()[0]
        print(f"  {BAD} Database connection failed: {msg}")
        if "password" in msg.lower():
            print("     → Wrong database password. Reset it in Project Settings → Database → Reset password.")
        return False


def write_env(values: dict[str, str]) -> None:
    lines = ENV.read_text().splitlines() if ENV.exists() else []
    seen: set[str] = set()
    out = []
    for line in lines:
        m = re.match(r"^([A-Z_0-9]+)=(.*)$", line)
        if m and m.group(1) in values:
            key = m.group(1)
            comment = re.search(r"\s+#.*$", m.group(2))
            out.append(f"{key}={values[key]}" + (f"  {comment.group(0).strip()}" if comment else ""))
            seen.add(key)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in values.items() if k not in seen]
    if ENV.exists():
        backup = ENV.with_name(f".env.backup-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(ENV, backup)
        print(f"  {OK} Old .env backed up to {backup.name}")
    ENV.write_text("\n".join(out) + "\n")
    ENV.chmod(0o600)
    print(f"  {OK} .env updated")


def main() -> None:
    print("HealthLens AI — Supabase setup\nHave your Supabase project open at https://supabase.com/dashboard")
    url, ref = get_project_url()
    publishable = get_key(
        "2) Publishable key", ("sb_publishable_", "eyJ"),
        "Project Settings → API Keys → 'Publishable key' (or legacy 'anon' key)",
    )
    secret = get_key(
        "3) Secret key", ("sb_secret_", "eyJ"),
        "Project Settings → API Keys → 'Secret keys' → reveal & copy (or legacy 'service_role' key)",
    )
    if publishable == secret:
        sys.exit(f"{BAD} Publishable and secret key are identical — copy each one separately.")
    dsn = get_database_url(ref)

    print("\nChecking against your project…")
    api_ok = check_api(url, publishable, secret)
    db_ok = check_db(dsn)
    if not (api_ok and db_ok):
        sys.exit(f"\n{BAD} Something didn't check out — .env was NOT changed. Fix the item marked ✘ and run again.")

    write_env({
        "DATABASE_URL": dsn,
        "AUTH_PROVIDER": "supabase",
        "STORAGE_BACKEND": "supabase",
        "SUPABASE_URL": url,
        "SUPABASE_ANON_KEY": publishable,
        "SUPABASE_SERVICE_ROLE_KEY": secret,
        "SUPABASE_JWT_SECRET": "",
    })
    print("\nAll set. Next: make migrate && make seed")


if __name__ == "__main__":
    main()
