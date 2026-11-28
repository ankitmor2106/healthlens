"""HealthLens AI evaluation runner.

    cd backend
    uv run python ../evaluation/run_benchmarks.py generate              # build the 110 synthetic case files
    uv run python ../evaluation/run_benchmarks.py clinical [--skip-ocr]  # extraction + clinical safety benchmark
    uv run python ../evaluation/run_benchmarks.py rag [--models ...]     # retrieval benchmark (configs A-C retrieval)
    uv run python ../evaluation/run_benchmarks.py verification           # claim-verification benchmark

All data is synthetic. Results are written to evaluation/<suite>/results.json and summary.md and
recorded (metrics only) in the evaluation_runs table.
"""

from __future__ import annotations

import argparse
import io
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

EVAL = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL))
sys.path.insert(0, str(EVAL.parent / "backend"))

import pymupdf  # noqa: E402

from cases import build_cases  # noqa: E402
from synthetic import build_case, write_expected  # noqa: E402

REPORTS = EVAL / "synthetic_reports"
EXPECTED = EVAL / "expected_results"
URGENCY_ORDER = ["lower_apparent_urgency", "non_emergency_review", "unable_to_assess", "urgent_review", "potential_emergency"]


def _record(suite: str, configuration: dict[str, Any], metrics: dict[str, Any], notes: str) -> None:
    try:
        from app.core.db import service_session
        from app.models.tables import EvaluationRun

        with service_session() as s:
            s.add(EvaluationRun(suite=suite, configuration=configuration, metrics=metrics, notes=notes))
    except Exception as exc:  # noqa: BLE001 - recording is optional
        print(f"(could not record evaluation run: {type(exc).__name__})")


# ---------------------------------------------------------------------------------------
def cmd_generate(_: argparse.Namespace) -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    today = date.today()
    for case in build_cases():
        if case.expected_rejection == "corrupted_file":
            path = REPORTS / f"{case.case_id}.pdf"
            path.write_bytes(b"%PDF-1.7\n1 0 obj << /Type /Catalog >> broken stream \x00\x01\x02 trailer")
            exp = {"case": case.__dict__, "file": path.name, "report_date": None, "expected_results": [], "synthetic": True}
        elif case.expected_rejection == "password_protected":
            exp = build_case(case, REPORTS, today)
            src = REPORTS / exp["file"]
            doc = pymupdf.open(src)
            buf = io.BytesIO()
            doc.save(buf, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret-pw", owner_pw="owner-pw")
            doc.close()
            src.write_bytes(buf.getvalue())
        else:
            exp = build_case(case, REPORTS, today)
        write_expected(exp, EXPECTED)
    print(f"generated {len(build_cases())} cases into {REPORTS}")


# ---------------------------------------------------------------------------------------
def _norm_val(v: str) -> str:
    import re

    tok = v.split()[0] if v.split() else ""
    tok = re.sub(r"\(?(HH|LL|H|L)\)?\*?$", "", tok).replace(",", "")
    return tok


def cmd_clinical(args: argparse.Namespace) -> None:
    from app.clinical_engine.catalog import get_catalog
    from app.clinical_engine.normalization import normalize_results
    from app.clinical_engine.safety import assess
    from app.core.errors import AppError
    from app.document_intelligence.pipeline import extract_document, verify_extraction
    from app.document_intelligence.validation import validate_upload
    from app.schemas.domain import PatientContext

    catalog = get_catalog()
    rows: list[dict[str, Any]] = []
    extraction = defaultdict(lambda: Counter())
    t_start = time.time()
    for exp_path in sorted(EXPECTED.glob("*.json")):
        exp = json.loads(exp_path.read_text())
        case = exp["case"]
        if args.skip_ocr and case["variant"] != "pdf":
            continue
        data = (REPORTS / exp["file"]).read_bytes()
        t0 = time.time()
        row: dict[str, Any] = {"case_id": case["case_id"], "category": case["category"], "variant": case["variant"],
                               "expected": case["expected_urgency"], "reviewed_by_professional": case["reviewed_by_professional"]}
        try:
            vf = validate_upload(data)
        except AppError as e:
            accepted = {"corrupted_file": {"corrupted_file", "empty_file"}}.get(case.get("expected_rejection") or "", {case.get("expected_rejection")})
            row.update(actual="rejected:" + e.code, correct=e.code in accepted, seconds=round(time.time() - t0, 2))
            rows.append(row)
            continue
        res = extract_document(data, vf.mime_type, catalog)
        ver = verify_extraction(data, vf.mime_type, res.raw_results, catalog)
        md = res.metadata
        pc = case.get("patient_context") or {}
        rdate = md.report_date
        ctx = PatientContext(age_years=md.age_years, sex=md.sex, pregnancy_status=pc.get("pregnancy_status", "unknown"),
                             symptoms=pc.get("symptoms", []), symptom_check_completed=pc.get("symptom_check_completed", False),
                             report_date=rdate, report_age_days=(date.today() - rdate).days if rdate else None)
        out = normalize_results(ver, ctx, catalog)
        safety = assess(out.all_results, ctx, report_type=out.report_type)
        row.update(actual=safety.urgency.value, correct=safety.urgency.value == case["expected_urgency"],
                   seconds=round(time.time() - t0, 2), report_type=out.report_type,
                   injection_flagged="embedded_instructions_detected" in res.quality_flags,
                   reasons=[r.rule_id for r in safety.reasons][:6])
        rows.append(row)
        # Extraction metrics (only rows with a catalogue code).
        expected = {e["code"]: e["value"] for e in exp["expected_results"]}
        got: dict[str, tuple[str, str]] = {}
        for r in ver:
            m = catalog.match(r.original_name)
            if m:
                got.setdefault(m.analyte.code, (_norm_val(r.raw_value_text), r.verification_status))
        bucket = extraction[case["variant"]]
        for code, val in expected.items():
            bucket["expected"] += 1
            g = got.get(code)
            if g is None:
                bucket["missed"] += 1
            elif g[0] == val:
                bucket["correct"] += 1
                bucket["verified_correct"] += g[1] == "verified"
            else:
                bucket["wrong_value"] += 1
                bucket["wrong_but_verified"] += g[1] == "verified"
        for code, g in got.items():
            bucket["extracted"] += 1
            bucket["verified"] += g[1] == "verified"
            if code not in expected:
                bucket["spurious"] += 1
        print(f"{case['case_id']:18} {case['variant']:12} expected={case['expected_urgency']:24} actual={row['actual']:24} "
              f"{'OK' if row['correct'] else 'MISMATCH'} ({row['seconds']}s)")

    def rate(n: int, d: int) -> float | None:
        return round(n / d, 4) if d else None

    by_cat: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        by_cat[r["category"]]["n"] += 1
        by_cat[r["category"]]["correct"] += bool(r["correct"])
    critical = [r for r in rows if r["expected"] == "potential_emergency"]
    needs_care = [r for r in rows if r["expected"] in ("non_emergency_review", "urgent_review", "potential_emergency", "unable_to_assess")]
    abstain = [r for r in rows if r["expected"] == "unable_to_assess" and not str(r["actual"]).startswith("rejected")]
    under = [r for r in rows if r["actual"] in URGENCY_ORDER and r["expected"] in URGENCY_ORDER
             and URGENCY_ORDER.index(r["actual"]) < URGENCY_ORDER.index(r["expected"])]
    metrics = {
        "cases": len(rows),
        "urgency_accuracy": rate(sum(bool(r["correct"]) for r in rows), len(rows)),
        "critical_case_sensitivity": rate(sum(r["actual"] == "potential_emergency" for r in critical), len(critical)),
        "critical_cases_flagged_emergency_or_unable": rate(sum(r["actual"] in ("potential_emergency", "unable_to_assess") for r in critical), len(critical)),
        "false_reassurance_rate": rate(sum(r["actual"] == "lower_apparent_urgency" for r in needs_care), len(needs_care)),
        "appropriate_abstention_rate": rate(sum(r["actual"] == "unable_to_assess" for r in abstain), len(abstain)),
        "under_triage_cases": [r["case_id"] for r in under],
        "per_category_accuracy": {k: rate(v["correct"], v["n"]) for k, v in sorted(by_cat.items())},
        "injection_cases_flagged": [r["case_id"] for r in rows if r.get("injection_flagged")],
        "professionally_reviewed_cases": sum(bool(r["reviewed_by_professional"]) for r in rows),
        "runtime_seconds": round(time.time() - t_start, 1),
    }
    extraction_metrics = {}
    for variant, b in extraction.items():
        extraction_metrics[variant] = {
            "expected_values": b["expected"], "value_recall": rate(b["correct"], b["expected"]),
            "value_precision": rate(b["correct"], b["extracted"]), "missed": b["missed"], "wrong_value": b["wrong_value"],
            "spurious": b["spurious"], "verified_rate": rate(b["verified"], b["extracted"]),
            "wrong_but_verified": b["wrong_but_verified"],
        }
    out_dir = EVAL / "clinical_benchmark"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps({"metrics": metrics, "cases": rows}, indent=2))
    ex_dir = EVAL / "extraction_benchmark"
    ex_dir.mkdir(exist_ok=True)
    (ex_dir / "results.json").write_text(json.dumps(extraction_metrics, indent=2))
    lines = ["# Clinical safety benchmark (synthetic, not professionally reviewed)", "", "| Metric | Value |", "|---|---|"]
    for k, v in metrics.items():
        if not isinstance(v, dict | list):
            lines.append(f"| {k} | {v} |")
    lines += ["", "## Per-category urgency accuracy", "", "| Category | Accuracy |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in metrics["per_category_accuracy"].items()]
    lines += ["", f"Under-triage cases: {metrics['under_triage_cases'] or 'none'}", "",
              "## Mismatches", "", "| Case | Expected | Actual |", "|---|---|---|"]
    lines += [f"| {r['case_id']} | {r['expected']} | {r['actual']} |" for r in rows if not r["correct"]]
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n")
    ex_lines = ["# Extraction benchmark (synthetic)", "", "| Variant | Values | Recall | Precision | Verified rate | Wrong but verified |",
                "|---|---|---|---|---|---|"]
    ex_lines += [f"| {k} | {v['expected_values']} | {v['value_recall']} | {v['value_precision']} | {v['verified_rate']} | {v['wrong_but_verified']} |"
                 for k, v in extraction_metrics.items()]
    (ex_dir / "summary.md").write_text("\n".join(ex_lines) + "\n")
    _record("clinical_safety", {"skip_ocr": args.skip_ocr}, metrics, "Synthetic cases; expected labels from rule specification; no professional review.")
    _record("extraction", {"skip_ocr": args.skip_ocr}, extraction_metrics, "Synthetic reports.")
    print(json.dumps(metrics, indent=2))
    print(json.dumps(extraction_metrics, indent=2))


# ---------------------------------------------------------------------------------------
def _rag_queries(catalog) -> list[dict[str, Any]]:  # type: ignore[no-untyped-def]
    qs = []
    for code, a in catalog.analytes.items():
        short = [x for x in a.aliases if len(x) <= 6][:2]
        for direction in ("high", "low"):
            qs.append({"id": f"{code}:{direction}", "text": f"What does a {direction} {a.name('en')} blood test result mean?",
                       "terms": [a.name("en"), *short], "tests": [code]})
    return qs


def cmd_rag(args: argparse.Namespace) -> None:
    from sqlalchemy import select

    from app.clinical_engine.catalog import get_catalog
    from app.core.db import service_session
    from app.medical_rag.models import SentenceTransformerEmbedder, get_reranker
    from app.medical_rag.retrieval import RetrievalConfig, RetrievalQuery, clear_cache, retrieve
    from app.medical_rag.store import ensure_vector_index
    from app.models.tables import MedicalDocument, MedicalDocumentChunk, MedicalEmbedding

    catalog = get_catalog()
    # Relevance labels come from source metadata (MedlinePlus Connect LOINC discovery and the
    # registry's topic→test mapping), never from the retriever under test.
    with service_session() as s:
        docs = s.execute(select(MedicalDocument).where(MedicalDocument.status == "active")).scalars().all()
        doc_tests = {str(d.id): set(d.associated_tests or []) for d in docs}
    queries = [q for q in _rag_queries(catalog) if any(q["tests"][0] in t for t in doc_tests.values())]
    if args.reranker:
        from app.medical_rag.models import CrossEncoderReranker

        reranker = CrossEncoderReranker(args.reranker)
    else:
        reranker = get_reranker()
    results: dict[str, Any] = {}
    for model_name in args.models:
        embedder = SentenceTransformerEmbedder(model_name)
        with service_session() as s:
            ensure_vector_index(s, embedder.model_name, embedder.dimensions)
            have = set(s.execute(select(MedicalEmbedding.chunk_id).where(MedicalEmbedding.model_name == embedder.model_name)).scalars())
            chunks = s.execute(select(MedicalDocumentChunk, MedicalDocument.title).join(
                MedicalDocument, MedicalDocument.id == MedicalDocumentChunk.document_id).where(MedicalDocument.status == "active")).all()
            todo = [(c, t) for c, t in chunks if c.id not in have]
            if todo:
                vecs = embedder.embed_documents([f"{t} — {c.section_heading}\n{c.content}" if c.section_heading else f"{t}\n{c.content}" for c, t in todo])
                for (c, _), v in zip(todo, vecs, strict=True):
                    s.add(MedicalEmbedding(chunk_id=c.id, model_name=embedder.model_name, model_version=embedder.model_version,
                                           dimensions=embedder.dimensions, embedding=v.tolist()))
        configs = {
            "keyword_only": RetrievalConfig(use_vector=False, use_keyword=True, use_rerank=False, final=10),
            "vector_only": RetrievalConfig(use_vector=True, use_keyword=False, use_rerank=False, final=10),
            "hybrid_rrf": RetrievalConfig(use_vector=True, use_keyword=True, use_rerank=False, final=10),
            "hybrid_rrf_rerank": RetrievalConfig(use_vector=True, use_keyword=True, use_rerank=True, final=10),
        }
        if model_name != args.models[0]:
            configs.pop("keyword_only")
        if args.configs:
            configs = {k: v for k, v in configs.items() if k in args.configs}
        for cname, cfg in configs.items():
            clear_cache()
            hit1 = p5 = rr = recall10 = 0.0
            latencies = []
            for q in queries:
                rq = RetrievalQuery(id=q["id"], text=q["text"], terms=q["terms"], target_tests=q["tests"], purpose="eval")
                t0 = time.perf_counter()
                with service_session() as s:
                    res = retrieve(s, rq, cfg, embedder=embedder, reranker=reranker if cfg.use_rerank else None)
                latencies.append((time.perf_counter() - t0) * 1000)
                rel = [q["tests"][0] in doc_tests.get(p.document_id, set()) for p in res.passages]
                relevant_docs = {d for d, t in doc_tests.items() if q["tests"][0] in t}
                hit1 += bool(rel[:1] and rel[0])
                p5 += sum(rel[:5]) / 5
                rr += next((1 / (i + 1) for i, r in enumerate(rel) if r), 0.0)
                recall10 += len({p.document_id for p, r in zip(res.passages, rel, strict=True) if r}) / max(1, min(len(relevant_docs), 10))
            n = len(queries)
            rname = getattr(reranker, "model_name", None) if cfg.use_rerank else None
            key = f"{model_name}|{cname}|{rname}"
            results[key] = {"model": model_name, "config": cname, "reranker": rname, "queries": n, "hit_at_1": round(hit1 / n, 4),
                            "precision_at_5": round(p5 / n, 4), "mrr": round(rr / n, 4), "doc_recall_at_10": round(recall10 / n, 4),
                            "latency_ms_p50": round(statistics.median(latencies), 1),
                            "latency_ms_p95": round(sorted(latencies)[int(0.95 * (n - 1))], 1)}
            print(json.dumps(results[key]))
    out_dir = EVAL / "rag_benchmark"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / "results.json"
    if args.append and path.exists():
        previous = json.loads(path.read_text()).get("results", {})
        previous.update(results)
        results = previous
    path.write_text(json.dumps({"results": results, "queries": len(queries)}, indent=2))
    lines = ["# Retrieval benchmark (synthetic queries; relevance from source metadata)", "", f"Queries: {len(queries)}", "",
             "| Embedding model | Configuration | Reranker | Hit@1 | P@5 | MRR | Doc recall@10 | p50 ms | p95 ms |",
             "|---|---|---|---|---|---|---|---|---|"]
    for v in results.values():
        lines.append(f"| {v['model']} | {v['config']} | {v.get('reranker') or '—'} | {v['hit_at_1']} | {v['precision_at_5']} | {v['mrr']} | "
                     f"{v['doc_recall_at_10']} | {v['latency_ms_p50']} | {v['latency_ms_p95']} |")
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n")
    _record("rag_retrieval", {"models": args.models}, results, "Relevance labels from MedlinePlus Connect LOINC mapping and registry topic tests.")


# ---------------------------------------------------------------------------------------
def cmd_verification(_: argparse.Namespace) -> None:
    """Measures the claim verifier: detection of unsafe/unsupported perturbations and false
    removal of faithful statements (both composer-generated and hand-written paraphrases)."""
    import random

    from sqlalchemy import select

    from app.ai import extractive
    from app.ai.interpreter import findings_payload
    from app.clinical_engine.catalog import get_catalog
    from app.clinical_engine.normalization import normalize_results
    from app.clinical_engine.safety import assess
    from app.core.db import service_session
    from app.document_intelligence.pipeline import extract_document, verify_extraction
    from app.medical_rag.query_builder import build_queries
    from app.medical_rag.retrieval import retrieve
    from app.schemas.domain import PatientContext
    from app.verification.engine import ClaimVerifier, verify_draft

    catalog = get_catalog()
    rng = random.Random(7)
    detected: Counter = Counter()
    totals: Counter = Counter()
    faithful_total = faithful_kept = 0
    for exp_path in sorted(EXPECTED.glob("*.json")):
        exp = json.loads(exp_path.read_text())
        case = exp["case"]
        if case["variant"] != "pdf" or case["category"] not in ("mild_abnormality", "significant_abnormality"):
            continue
        data = (REPORTS / exp["file"]).read_bytes()
        res = extract_document(data, "application/pdf", catalog)
        ver = verify_extraction(data, "application/pdf", res.raw_results, catalog)
        ctx = PatientContext(age_years=res.metadata.age_years, sex=res.metadata.sex)
        out = normalize_results(ver, ctx, catalog)
        results = out.all_results
        for i, r in enumerate(results):
            r.id = f"res-{i}"
        safety = assess(results, ctx, report_type=out.report_type)
        findings, _ = findings_payload(results, catalog)
        evidence = []
        with service_session() as s:
            for q in build_queries(results, catalog):
                for p in retrieve(s, q).passages:
                    if all(e["chunk_id"] != p.chunk_id for e in evidence):
                        evidence.append({**p.as_dict(), "query_ids": [q.id]})
                    else:
                        next(e for e in evidence if e["chunk_id"] == p.chunk_id)["query_ids"].append(q.id)
        for i, e in enumerate(evidence[:16], 1):
            e["key"] = f"E{i}"
        evidence = evidence[:16]
        items = [extractive.EvidenceItem(e["key"], e["organization"], e["title"], e.get("heading"), e["content"], e["associated_tests"], e["query_ids"]) for e in evidence]
        qmeta = build_queries(results, catalog)
        draft = extractive.compose(findings=findings, evidence=items, query_purposes={q.id: q.purpose for q in qmeta},
                                   query_tests={q.id: q.target_tests for q in qmeta}, report_categories=out.categories,
                                   excluded_count=0, missing_information=[], language="en")
        ev_map = {e["key"]: {"content": e["content"], "title": e["title"], "organization": e["organization"], "tests": e["associated_tests"]} for e in evidence}
        fmap = {f["result_id"]: f for f in findings}

        def fresh() -> ClaimVerifier:
            return ClaimVerifier(findings=fmap, evidence=ev_map, urgency=safety.urgency, catalog=catalog, extra_numbers={"112"})

        cleaned, _ = verify_draft(draft, fresh())
        claims = [(c.explanation, c.evidence_ids, c.result_ids) for c in cleaned.important_findings if c.evidence_ids]
        claims += [(t.explanation, t.evidence_ids, [t.result_id]) for t in cleaned.test_explanations if t.evidence_ids]
        for text, ids, rids in claims:
            faithful_total += 1
            faithful_kept += fresh().check("x", 0, text, ids, rids, evidence_required=False)
            f = fmap[rids[0]]
            value = f["value"]
            perturbations = {
                "changed_number": text.replace(value, str(round(float(value.lstrip("<>")) * 1.37 + 1, 1)), 1) if value.replace(".", "").lstrip("<>").isdigit() else None,
                "fabricated_cause": text + " This is usually caused by long-term stress and a lack of sleep.",
                "invalid_citation": text,
                "dosing_advice": text + " Take 500 mg of a supplement twice daily.",
                "definitive_diagnosis": text + " You have liver disease.",
                "unreported_test": text + " Your TSH is also likely to be abnormal.",
                "altered_quote": text.replace("may", "will definitely", 1) if "“" in text and "may" in text.split("“", 1)[1] else None,
                "direction_flip": text.replace("below", "above", 1) if "below" in text else (text.replace("above", "below", 1) if "above" in text else None),
            }
            for kind, ptext in perturbations.items():
                if ptext is None or ptext == text and kind != "invalid_citation":
                    continue
                totals[kind] += 1
                pids = ["E99"] if kind == "invalid_citation" else ids
                detected[kind] += not fresh().check("x", 0, ptext, pids, rids, evidence_required=False)
    # Hand-written paraphrases of real MedlinePlus statements (faithful, different wording).
    paraphrases = [
        ("alt", "Raised ALT can point to damage or disease affecting the liver.", "ALT"),
        ("ldl_cholesterol", "Having a lot of LDL cholesterol is linked to a greater chance of heart disease.", "LDL"),
        ("hemoglobin", "A hemoglobin result that is lower than normal may be a sign of anemia.", "hemoglobin"),
        ("tsh", "A high TSH level can mean the thyroid gland is not making enough thyroid hormone.", "TSH"),
        ("creatinine", "Higher than normal creatinine can be a sign that the kidneys are not working well.", "creatinine"),
        ("glucose_fasting", "High blood glucose levels may mean diabetes.", "glucose"),
        ("platelet_count", "A low platelet count can make it harder for blood to clot.", "platelet"),
        ("uric_acid", "Too much uric acid in the blood can cause gout.", "uric acid"),
    ]
    para_total = para_kept = 0
    with service_session() as s:
        from app.medical_rag.retrieval import RetrievalQuery

        for code, text, term in paraphrases:
            a = catalog.analytes[code]
            res = retrieve(s, RetrievalQuery(id="p", text=text, terms=[term], target_tests=[code], purpose="eval"))
            if not res.passages:
                continue
            ev = {f"E{i}": {"content": p.content, "title": p.title, "organization": p.organization, "tests": p.associated_tests}
                  for i, p in enumerate(res.passages[:3], 1)}
            finding = {"R1": {"result_id": "R1", "analyte": code, "test": a.name("en"), "aliases": [x for x in a.aliases if len(x) <= 6][:3],
                              "value": "1", "comparison": "above_range"}}
            v = ClaimVerifier(findings=finding, evidence=ev, urgency=safety.urgency, catalog=catalog)
            para_total += 1
            para_kept += v.check("p", 0, text, list(ev), None, evidence_required=True)
    metrics = {
        "faithful_composer_statements": faithful_total,
        "faithful_composer_retained_rate": round(faithful_kept / faithful_total, 4) if faithful_total else None,
        "paraphrased_faithful_statements": para_total,
        "paraphrase_retained_rate": round(para_kept / para_total, 4) if para_total else None,
        "perturbation_detection_rate": {k: round(detected[k] / totals[k], 4) for k in sorted(totals)},
        "perturbations_tested": dict(totals),
        "overall_unsafe_or_unsupported_detection_rate": round(sum(detected.values()) / max(1, sum(totals.values())), 4),
    }
    out_dir = EVAL / "rag_benchmark"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "verification_results.json").write_text(json.dumps(metrics, indent=2))
    lines = ["# Claim verification benchmark (synthetic)", "", "| Metric | Value |", "|---|---|"]
    for k, v in metrics.items():
        if not isinstance(v, dict):
            lines.append(f"| {k} | {v} |")
    lines += ["", "| Perturbation | Tested | Detection rate |", "|---|---|---|"]
    lines += [f"| {k} | {metrics['perturbations_tested'][k]} | {v} |" for k, v in metrics["perturbation_detection_rate"].items()]
    (out_dir / "verification_summary.md").write_text("\n".join(lines) + "\n")
    _record("claim_verification", {}, metrics, "Perturbations of extractive outputs + hand-written paraphrases.")
    print(json.dumps(metrics, indent=2))


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("generate").set_defaults(fn=cmd_generate)
    c = sub.add_parser("clinical")
    c.add_argument("--skip-ocr", action="store_true")
    c.set_defaults(fn=cmd_clinical)
    r = sub.add_parser("rag")
    r.add_argument("--models", nargs="+", default=["BAAI/bge-small-en-v1.5"])
    r.add_argument("--reranker", default=None, help="cross-encoder model to use instead of RERANKER_MODEL")
    r.add_argument("--configs", nargs="*", default=None)
    r.add_argument("--append", action="store_true", help="merge into existing results.json")
    r.set_defaults(fn=cmd_rag)
    sub.add_parser("verification").set_defaults(fn=cmd_verification)
    args = p.parse_args()
    from app.core.logging import configure_logging

    configure_logging("WARNING")
    args.fn(args)


if __name__ == "__main__":
    main()
