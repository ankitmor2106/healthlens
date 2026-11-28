"""Operational commands.

    python -m app.manage set-role --email someone@example.com --role admin        # admin | clinical_reviewer | user
    python -m app.manage sync-rules                                               # load clinical rules YAML into the DB
    python -m app.manage check-config                                             # validate configuration (no secrets printed)
    python -m app.manage ai-models                                                # Gemini models available to AI_API_KEY
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import service_session
from app.models.tables import AuthUser, Profile


def set_role(email: str, role: str) -> None:
    with service_session() as s:
        if get_settings().auth_provider == "local":
            user_id = s.execute(select(AuthUser.id).where(AuthUser.email == email.lower())).scalar_one_or_none()
        else:
            from sqlalchemy import text

            user_id = s.execute(text("select id from auth.users where lower(email) = :e"), {"e": email.lower()}).scalar_one_or_none()
        if user_id is None:
            sys.exit("user not found")
        profile = s.get(Profile, user_id)
        if profile is None:
            profile = Profile(id=user_id)
            s.add(profile)
        profile.role = role
    print(f"role set to {role}")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sr = sub.add_parser("set-role")
    sr.add_argument("--email", required=True)
    sr.add_argument("--role", required=True, choices=["user", "admin", "clinical_reviewer"])
    sub.add_parser("sync-rules")
    sub.add_parser("check-config")
    sub.add_parser("ai-models", help="list Gemini models available to AI_API_KEY")
    args = p.parse_args()
    if args.cmd == "set-role":
        set_role(args.email, args.role)
    elif args.cmd == "sync-rules":
        from app.services.rules_sync import sync_rules

        print(f"{sync_rules()} rule version(s) written")
    elif args.cmd == "ai-models":
        from app.ai.providers.gemini_provider import list_models

        print("\n".join(list_models()))
    else:
        s = get_settings()
        print({"env": s.app_env.value, "demo_mode": s.demo_mode, **s.public_config()})


if __name__ == "__main__":
    main()
