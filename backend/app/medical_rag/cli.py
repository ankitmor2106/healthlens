"""Knowledge base CLI.

python -m app.medical_rag.cli sources                 # list registry sources
python -m app.medical_rag.cli ingest --source medlineplus_lab_tests [--write-snapshot]
python -m app.medical_rag.cli seed                    # ingest all enabled sources from snapshots (offline)
python -m app.medical_rag.cli update-check            # live re-fetch, version changed docs, archive removed
python -m app.medical_rag.cli status                  # document / chunk / embedding counts
python -m app.medical_rag.cli search "high ALT"       # debug a hybrid search
python -m app.medical_rag.cli review --document-id ID --decision approved --reviewer "Dr X" --type clinical
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid

from sqlalchemy import func, select

from app.core.db import service_session
from app.core.logging import configure_logging
from app.medical_rag.ingestion import ingest_all, ingest_source
from app.medical_rag.retrieval import RetrievalQuery, retrieve
from app.medical_rag.sources import load_registry
from app.models.tables import KnowledgeReviewRecord, MedicalDocument, MedicalDocumentChunk, MedicalEmbedding


def cmd_sources(_: argparse.Namespace) -> None:
    for s in load_registry().sources.values():
        state = "ENABLED " if s.enabled else "disabled"
        print(f"{state} {s.id:34} tier={s.authority_tier} {s.license[:60]}")
        if not s.enabled and s.blocked_reason:
            print(f"         blocked: {s.blocked_reason}")


def cmd_ingest(args: argparse.Namespace) -> None:
    report = ingest_source(args.source, from_snapshot=args.from_snapshot, write_snapshot=args.write_snapshot, trigger=args.trigger)
    print(json.dumps({k: v for k, v in report.as_dict().items() if k != "documents"}, indent=2))


def cmd_seed(args: argparse.Namespace) -> None:
    for r in ingest_all(from_snapshot=True, trigger="seed"):
        print(json.dumps({k: v for k, v in r.as_dict().items() if k != "documents"}))


def cmd_update(args: argparse.Namespace) -> None:
    for spec in load_registry().enabled():
        try:
            r = ingest_source(spec.id, trigger=args.trigger, mode="update_check", write_snapshot=args.write_snapshot)
            print(json.dumps({k: v for k, v in r.as_dict().items() if k != "documents"}))
        except (ValueError, PermissionError) as exc:
            print(json.dumps({"source": spec.id, "skipped": str(exc)}))


def cmd_status(_: argparse.Namespace) -> None:
    with service_session() as s:
        rows = s.execute(
            select(MedicalDocument.source_id, MedicalDocument.status, MedicalDocument.review_status, func.count()).group_by(
                MedicalDocument.source_id, MedicalDocument.status, MedicalDocument.review_status
            )
        ).all()
        for r in rows:
            print(f"{r[0]:30} status={r[1]:9} review={r[2]:18} documents={r[3]}")
        print("chunks:", s.execute(select(func.count(MedicalDocumentChunk.id))).scalar())
        for model, n in s.execute(select(MedicalEmbedding.model_name, func.count()).group_by(MedicalEmbedding.model_name)).all():
            print(f"embeddings[{model}]: {n}")


def cmd_search(args: argparse.Namespace) -> None:
    with service_session() as s:
        res = retrieve(
            s, RetrievalQuery(id="cli", text=args.query, terms=args.terms or [args.query], target_tests=args.tests or [], purpose="debug")
        )
        print(f"status={res.status} timings={res.timings_ms}")
        for p in res.passages:
            print(f"- [{p.rerank_score}] {p.title} / {p.heading} ({p.organization}) {p.url}")
            print(f"    {p.content[:220]}…")


def cmd_review(args: argparse.Namespace) -> None:
    if args.type == "clinical" and args.decision == "approved" and not args.reviewer:
        sys.exit("clinical approval requires --reviewer")
    with service_session() as s:
        doc = s.get(MedicalDocument, uuid.UUID(args.document_id))
        if doc is None:
            sys.exit("document not found")
        s.add(
            KnowledgeReviewRecord(
                document_id=doc.id,
                reviewer_label=args.reviewer or "unnamed",
                review_type=args.type,
                decision=args.decision,
                notes=args.notes,
            )
        )
        if args.decision == "rejected":
            doc.review_status, doc.status = "rejected", "archived"
        elif args.type == "clinical" and args.decision == "approved":
            doc.review_status = "clinician_approved"
        print(f"recorded {args.type} review: {args.decision} for {doc.title}")


def main() -> None:
    configure_logging("WARNING")
    p = argparse.ArgumentParser(description="HealthLens knowledge base CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources").set_defaults(fn=cmd_sources)
    ing = sub.add_parser("ingest")
    ing.add_argument("--source", required=True)
    ing.add_argument("--from-snapshot", action="store_true")
    ing.add_argument("--write-snapshot", action="store_true")
    ing.add_argument("--trigger", default="cli", choices=["cli", "n8n", "schedule", "api", "seed"])
    ing.set_defaults(fn=cmd_ingest)
    sub.add_parser("seed").set_defaults(fn=cmd_seed)
    up = sub.add_parser("update-check")
    up.add_argument("--trigger", default="cli", choices=["cli", "n8n", "schedule", "api"])
    up.add_argument("--write-snapshot", action="store_true")
    up.set_defaults(fn=cmd_update)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    se = sub.add_parser("search")
    se.add_argument("query")
    se.add_argument("--terms", nargs="*")
    se.add_argument("--tests", nargs="*")
    se.set_defaults(fn=cmd_search)
    rv = sub.add_parser("review")
    rv.add_argument("--document-id", required=True)
    rv.add_argument("--decision", required=True, choices=["approved", "rejected", "needs_changes"])
    rv.add_argument("--type", default="editorial", choices=["editorial", "clinical"])
    rv.add_argument("--reviewer")
    rv.add_argument("--notes")
    rv.set_defaults(fn=cmd_review)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
