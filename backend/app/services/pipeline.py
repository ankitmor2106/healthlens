"""Report analysis pipeline stages.

Each stage is idempotent, persists its outputs, and can be invoked either by the built-in
worker or by n8n through the authenticated internal API (same code path, no duplicated
logic). Stage order:

    validate → extract → verify_extraction → normalize → safety → retrieve → interpret
             → verify_claims → finalize

Safety runs before any retrieval or AI step and immediately persists a preliminary analysis,
so verified emergency warnings never wait for (or depend on) RAG or the LLM.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.ai.interpreter import interpret
from app.ai.providers import ExtractiveProvider
from app.ai.providers import get_provider
from app.ai.schemas import InterpretationDraft
from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.normalization import normalize_results
from app.clinical_engine.safety import assess, get_rules
from app.core.config import get_settings
from app.core.consent_versions import AI_PROCESSING_CONSENT_VERSION
from app.core.db import service_session
from app.core.errors import PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger
from app.document_intelligence.pipeline import extract_document, verify_extraction
from app.document_intelligence.lab_parser import redact_identifiers
from app.education.engine import build_education
from app.medical_rag.query_builder import build_document_queries, build_queries
from app.medical_rag.retrieval import retrieve
from app.medical_rag.store import knowledge_version
from app.models.tables import (
    AnalysisCitation,
    AnalysisFinding,
    ClinicalRuleEvaluation,
    Consent,
    MedicalDocument,
    MedicalDocumentChunk,
    Report,
    ReportAnalysis,
    ReportAnalysisJob,
    ReportPage,
    UserPreferences,
)
from app.schemas.domain import RawResult, SafetyAssessment, Urgency
from app.services import audit
from app.services.analysis_view import compose_view
from app.services.context import build_context, load_results, result_to_row
from app.services.storage import get_storage
from app.verification.engine import ClaimVerifier, verify_draft

log = get_logger(__name__)

STAGES = ["validate", "extract", "verify_extraction", "normalize", "safety", "retrieve", "interpret", "verify_claims", "finalize"]
WORKFLOW_VERSION = "pipeline-2026.12-1"
MAX_EVIDENCE = 16


@dataclass(slots=True)
class StageResult:
    job_id: str
    stage: str
    status: str  # done | paused | completed | failed
    next_stage: str | None
    job_status: str
    preliminary_urgency: str | None = None


def _now() -> datetime:
    return datetime.now(UTC)


def _next(stage: str) -> str | None:
    i = STAGES.index(stage)
    return STAGES[i + 1] if i + 1 < len(STAGES) else None


def _mark(job: ReportAnalysisJob, stage: str, state: str, **extra: Any) -> None:
    stages = dict(job.stages or {})
    entry = dict(stages.get(stage, {}))
    entry["status"] = state
    entry.update(extra)
    stages[stage] = entry
    job.stages = stages
    flag_modified(job, "stages")


def _set_output(job: ReportAnalysisJob, key: str, value: Any) -> None:
    outputs = dict(job.stage_outputs or {})
    outputs[key] = value
    job.stage_outputs = outputs
    flag_modified(job, "stage_outputs")


def _language(s: Session, user_id: uuid.UUID) -> str:
    pref = s.get(UserPreferences, user_id)
    return pref.language if pref else "en"


def _report_text(s: Session, report_id: uuid.UUID) -> str:
    pages = s.execute(
        select(ReportPage.text_content)
        .where(ReportPage.report_id == report_id)
        .order_by(ReportPage.page_number)
    ).scalars().all()
    return redact_identifiers("\n\n".join(p or "" for p in pages))


def _has_ai_processing_consent(s: Session, user_id: uuid.UUID) -> bool:
    return bool(
        s.execute(
            select(Consent.granted)
            .where(
                Consent.user_id == user_id,
                Consent.consent_type == "ai_processing",
                Consent.version == AI_PROCESSING_CONSENT_VERSION,
            )
            .order_by(Consent.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
    )


# ---------------------------------------------------------------------------------------
# Stages
# ---------------------------------------------------------------------------------------
def stage_validate(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    consent = s.execute(
        select(Consent.granted)
        .where(Consent.user_id == report.user_id, Consent.consent_type == "medical_data_processing")
        .order_by(Consent.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if not consent:
        raise PermanentProcessingError("consent_required", "Consent to process medical data is required before analysis.")
    get_storage().get(report.storage_path)  # existence + decryptability check
    report.status = "processing"


def stage_extract(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    data = get_storage().get(report.storage_path)
    try:
        result = extract_document(data, report.mime_type, get_catalog())
    except PermanentProcessingError:
        raise
    except Exception as exc:
        log.error("extraction failed", fields={"error": type(exc).__name__})
        raise PermanentProcessingError("extraction_failed", "The report could not be read.") from exc
    s.execute(delete(ReportPage).where(ReportPage.report_id == report.id))
    for p in result.pages:
        s.add(
            ReportPage(
                report_id=report.id,
                user_id=report.user_id,
                page_number=p.page_number,
                extraction_method=p.method,
                ocr_engine=p.ocr_engine,
                width=p.width,
                height=p.height,
                rotation_applied=p.rotation_applied,
                deskew_angle=p.deskew_angle,
                mean_confidence=p.mean_confidence,
                char_count=p.char_count,
                quality_flags=p.quality_flags,
                text_content=redact_identifiers(p.text[:100_000]),
            )
        )
    md = result.metadata
    report.page_count = len(result.pages)
    report.extraction_method = result.extraction_method
    report.report_date = report.report_date or md.report_date
    report.lab_name = md.lab_name
    ctx = dict(report.context or {})
    demo = {k: v for k, v in {"age_years": md.age_years, "sex": md.sex}.items() if v is not None}
    if demo:
        ctx["report_demographics"] = demo
    ctx["quality_flags"] = result.quality_flags
    report.context = ctx
    _set_output(job, "raw_results", [r.model_dump(mode="json") for r in result.raw_results])
    _set_output(
        job,
        "extraction",
        {
            "pages": len(result.pages),
            "method": result.extraction_method,
            "candidates": len(result.raw_results),
            "quality_flags": result.quality_flags,
        },
    )


def stage_verify_extraction(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    raw = [RawResult.model_validate(r) for r in (job.stage_outputs or {}).get("raw_results", [])]
    if not raw:
        return
    data = get_storage().get(report.storage_path)
    verified = verify_extraction(data, report.mime_type, raw, get_catalog())
    _set_output(job, "raw_results", [r.model_dump(mode="json") for r in verified])
    counts: dict[str, int] = {}
    for r in verified:
        counts[r.verification_status] = counts.get(r.verification_status, 0) + 1
    _set_output(job, "extraction_verification", counts)


def _apply_confirmations(raw: list[RawResult], confirmations: dict[str, Any]) -> list[RawResult]:
    out = []
    for r in raw:
        c = confirmations.get(str(r.row_index))
        if not c:
            out.append(r)
            continue
        notes = list(r.verification_notes) + [
            {"type": "user_clarification", "action": c["action"], "original_value": r.raw_value_text, "at": c.get("at")}
        ]
        if c["action"] == "confirm":
            out.append(r.model_copy(update={"verification_status": "user_confirmed", "verification_notes": notes, "ocr_suspicions": []}))
        elif c["action"] == "correct" and c.get("value"):
            out.append(
                r.model_copy(
                    update={
                        "raw_value_text": str(c["value"])[:40],
                        "verification_status": "user_confirmed",
                        "verification_notes": notes,
                        "ocr_suspicions": [],
                        "extraction_source": r.extraction_source,
                    }
                )
            )
        elif c["action"] == "exclude":
            out.append(r.model_copy(update={"verification_status": "excluded", "verification_notes": notes}))
        else:
            out.append(r)
    return out


def stage_normalize(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    raw = [RawResult.model_validate(r) for r in (job.stage_outputs or {}).get("raw_results", [])]
    confirmations = (report.context or {}).get("confirmations") or {}
    raw = _apply_confirmations(raw, confirmations)
    ctx = build_context(s, report)
    out = normalize_results(raw, ctx, get_catalog())
    for r in out.results:
        if r.verification_status in ("user_confirmed", "excluded"):
            continue
    # user-confirmed rows keep that status even if normalisation found suspicions
    for r, src in zip(out.results, raw, strict=True):
        if src.verification_status in ("user_confirmed", "excluded"):
            r.verification_status = src.verification_status
    s.execute(delete(ClinicalRuleEvaluation).where(ClinicalRuleEvaluation.report_id == report.id))
    s.execute(
        delete(AnalysisFinding).where(
            AnalysisFinding.analysis_id.in_(select(ReportAnalysis.id).where(ReportAnalysis.report_id == report.id))
        )
    )
    from app.models.tables import ExtractedTestResult

    s.execute(delete(ExtractedTestResult).where(ExtractedTestResult.report_id == report.id))
    for r in out.all_results:
        s.add(result_to_row(r, report))
    report.report_type = out.report_type
    _set_output(
        job,
        "normalize",
        {
            "report_type": out.report_type,
            "categories": out.categories,
            "unrecognized": out.unrecognized_count,
            "inconsistencies": [i.model_dump() for i in out.inconsistencies],
            "notes": out.notes,
        },
    )


def stage_safety(s: Session, job: ReportAnalysisJob, report: Report) -> bool:
    """Returns False when the job must pause for clarification."""
    results = load_results(s, report.id)
    ctx = build_context(s, report)
    lang = _language(s, report.user_id)
    safety = assess(results, ctx, report_type=report.report_type or "unknown", language=lang)
    rules = get_rules()
    for ev in safety.evaluations:
        s.add(
            ClinicalRuleEvaluation(
                job_id=job.id,
                report_id=report.id,
                user_id=report.user_id,
                rule_id=ev.rule_id,
                rule_version=ev.rule_version,
                ruleset_version=rules.version,
                triggered=ev.triggered,
                urgency_level=ev.urgency.value if ev.urgency else None,
                result_id=uuid.UUID(ev.result_id) if ev.result_id else None,
                inputs=ev.inputs,
                explanation=ev.explanation,
            )
        )
    analysis = _current_analysis(s, report, job)
    analysis.status = "preliminary" if analysis.status != "completed" else analysis.status
    analysis.urgency_level = safety.urgency.value
    analysis.safety = safety.model_dump(mode="json")
    analysis.rules_version = rules.version
    analysis.report_type = report.report_type
    analysis.language = lang
    job.preliminary_urgency = safety.urgency.value
    _set_output(job, "safety", {"urgency": safety.urgency.value})
    skipped = bool((report.context or {}).get("clarification_skipped"))
    pending = [c.model_dump() for c in safety.unverified_safety_values]
    if pending and not skipped:
        job.clarification_items = pending
        return False
    job.clarification_items = []
    return True


def _current_analysis(s: Session, report: Report, job: ReportAnalysisJob) -> ReportAnalysis:
    analysis = s.execute(select(ReportAnalysis).where(ReportAnalysis.job_id == job.id)).scalar_one_or_none()
    if analysis is None:
        version = (s.execute(select(func.max(ReportAnalysis.version)).where(ReportAnalysis.report_id == report.id)).scalar() or 0) + 1
        analysis = ReportAnalysis(
            report_id=report.id,
            user_id=report.user_id,
            job_id=job.id,
            version=version,
            status="preliminary",
            urgency_level="unable_to_assess",
            safety={},
            is_demo=get_settings().demo_mode or report.is_demo,
        )
        s.add(analysis)
        s.flush()
    return analysis


def stage_retrieve(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    results = load_results(s, report.id)
    catalog = get_catalog()
    if report.report_type in ("unsupported", "unknown") or not any(r.is_trusted and r.analyte_code for r in results):
        page_texts = list(
            s.execute(
                select(ReportPage.text_content)
                .where(ReportPage.report_id == report.id)
                .order_by(ReportPage.page_number)
            ).scalars().all()
        )
        queries = build_document_queries([p or "" for p in page_texts])
        if not queries:
            _set_output(job, "retrieval", {"evidence": [], "queries": [], "status": "skipped_no_safe_document_context"})
            return
    else:
        queries = build_queries(results, catalog)
    pool: dict[str, dict[str, Any]] = {}
    stats = []
    kb_version = knowledge_version(s)
    try:
        for q in queries:
            res = retrieve(s, q, kb_version=kb_version)
            stats.append(
                {"query_id": q.id, "purpose": q.purpose, "status": res.status, "passages": len(res.passages), "timings_ms": res.timings_ms}
            )
            for rank, p in enumerate(res.passages, start=1):
                entry = pool.get(p.chunk_id)
                if entry is None:
                    entry = {**p.as_dict(), "query_ids": [], "best_rank": rank}
                    pool[p.chunk_id] = entry
                entry["query_ids"].append(q.id)
                entry["best_rank"] = min(entry["best_rank"], rank)
    except Exception as exc:
        log.error("retrieval failed", fields={"error": type(exc).__name__})
        raise TransientProcessingError("retrieval_failed") from exc
    ranked = sorted(pool.values(), key=lambda e: (e["best_rank"], -(e.get("rerank_score") or 0)))[:MAX_EVIDENCE]
    evidence = []
    for i, e in enumerate(ranked, start=1):
        e["key"] = f"E{i}"
        evidence.append(e)
    from app.medical_rag.models import get_embedder, get_reranker

    reranker = get_reranker()
    _set_output(
        job,
        "retrieval",
        {
            "evidence": evidence,
            "queries": [{"id": q.id, "purpose": q.purpose, "tests": q.target_tests} for q in queries],
            "stats": stats,
            "knowledge_version": kb_version,
            "embedding_model": get_embedder().model_name,
            "reranker_model": reranker.model_name if reranker else None,
        },
    )


def stage_interpret(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    results = load_results(s, report.id)
    ctx = build_context(s, report)
    analysis = _current_analysis(s, report, job)
    safety = SafetyAssessment.model_validate(analysis.safety)
    retrieval = (job.stage_outputs or {}).get("retrieval", {})
    evidence = retrieval.get("evidence", [])
    queries = retrieval.get("queries", [])
    normalize_out = (job.stage_outputs or {}).get("normalize", {})
    lang = _language(s, report.user_id)
    provider = get_provider()
    document_text = _report_text(s, report.id)
    if provider.generation_mode != "extractive" and not _has_ai_processing_consent(s, report.user_id):
        provider = ExtractiveProvider()
    outcome = interpret(
        results=results,
        context=ctx,
        safety=safety,
        evidence=evidence,
        query_purposes={q["id"]: q["purpose"] for q in queries},
        query_tests={q["id"]: q["tests"] for q in queries},
        report_type=report.report_type or "unknown",
        categories=normalize_out.get("categories", []),
        language=lang,
        catalog=get_catalog(),
        provider=provider,
        document_text=document_text,
    )
    _set_output(
        job,
        "interpretation",
        {
            "draft": outcome.draft.model_dump(),
            "verification": outcome.verification.as_dict(),
            "mode": outcome.generation_mode,
            "provider": outcome.provider,
            "model": outcome.model,
            "prompt_version": outcome.prompt_version,
            "attempts": outcome.attempts,
            "findings_map": outcome.findings_map,
            "evidence_map": outcome.evidence_map,
            "translation": outcome.translation,
            "language": lang,
        },
    )


def stage_verify_claims(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    """Independent re-verification of the stored draft against the database: every cited
    chunk must still exist in an active, approved document; every claim is re-checked."""
    out = (job.stage_outputs or {}).get("interpretation")
    if not out:
        raise PermanentProcessingError("interpretation_missing", "The explanation step did not complete.")
    evidence = (job.stage_outputs or {}).get("retrieval", {}).get("evidence", [])
    settings = get_settings()
    allowed = ["clinician_approved"] + (["source_verified"] if settings.knowledge_allow_source_verified else [])
    chunk_ids = [uuid.UUID(e["chunk_id"]) for e in evidence]
    live = set()
    if chunk_ids:
        live = {
            str(r)
            for r in s.execute(
                select(MedicalDocumentChunk.id)
                .join(MedicalDocument, MedicalDocument.id == MedicalDocumentChunk.document_id)
                .where(
                    MedicalDocumentChunk.id.in_(chunk_ids), MedicalDocument.status == "active", MedicalDocument.review_status.in_(allowed)
                )
            ).scalars()
        }
    valid_evidence = [e for e in evidence if e["chunk_id"] in live]
    results = load_results(s, report.id)
    from app.ai.interpreter import findings_payload

    findings, _ = findings_payload(results, get_catalog())
    analysis = _current_analysis(s, report, job)
    verifier = ClaimVerifier(
        findings={f["result_id"]: f for f in findings},
        evidence={e["key"]: {"content": e["content"], "title": e["title"], "organization": e.get("organization", ""), "tests": e.get("associated_tests", [])} for e in valid_evidence},
        urgency=Urgency(analysis.urgency_level),
        catalog=get_catalog(),
        extra_numbers={settings.emergency_number, str(sum(1 for r in results if r.analyte_code and not r.is_trusted and not r.is_calculated))},
    )
    document_text = _report_text(s, report.id)
    if document_text:
        from app.medical_rag.text import detect_tests

        verifier.evidence["D1"] = {
            "content": document_text,
            "title": "Uploaded report text",
            "organization": "Uploaded report",
            "tests": sorted(detect_tests(document_text, get_catalog())),
        }
    draft = InterpretationDraft.model_validate(out["draft"])
    cleaned, report_v = verify_draft(draft, verifier)
    first = out.get("verification", {})
    combined = report_v.as_dict()
    combined["generation_stage"] = first
    combined["evidence_not_in_index"] = len(evidence) - len(valid_evidence)
    out = dict(out)
    out["draft"] = cleaned.model_dump()
    out["final_verification"] = combined
    _set_output(job, "interpretation", out)


def stage_finalize(s: Session, job: ReportAnalysisJob, report: Report) -> None:
    results = load_results(s, report.id)
    ctx = build_context(s, report)
    analysis = _current_analysis(s, report, job)
    safety = SafetyAssessment.model_validate(analysis.safety)
    outputs = job.stage_outputs or {}
    interp = outputs.get("interpretation", {})
    retrieval = outputs.get("retrieval", {})
    draft = InterpretationDraft.model_validate(interp["draft"])
    evidence = retrieval.get("evidence", [])
    citation_lookup = {e["key"]: {"title": e["title"], "organization": e["organization"]} for e in evidence}
    education = build_education(draft, results, ctx, safety, get_rules(), analysis.language, citation_lookup)
    view = compose_view(
        report=report,
        results=results,
        safety=safety,
        draft=draft,
        interp=interp,
        evidence=evidence,
        education=education,
        normalize_out=outputs.get("normalize", {}),
        context=ctx,
    )
    s.execute(delete(AnalysisFinding).where(AnalysisFinding.analysis_id == analysis.id))
    s.execute(delete(AnalysisCitation).where(AnalysisCitation.analysis_id == analysis.id))
    fmap = interp.get("findings_map", {})
    for order, f in enumerate(view["important_findings"]):
        rid = fmap.get((f.get("result_refs") or [None])[0] or "")
        s.add(
            AnalysisFinding(
                analysis_id=analysis.id,
                user_id=report.user_id,
                result_id=uuid.UUID(rid) if rid and len(rid) == 36 else None,
                analyte_code=f.get("analyte_code"),
                finding_type=f["type"],
                title=f["title"][:300],
                explanation=f.get("explanation"),
                evidence_status=f["evidence_status"],
                display_order=order,
            )
        )
    for c in view["citations"]:
        s.add(
            AnalysisCitation(
                analysis_id=analysis.id,
                user_id=report.user_id,
                evidence_key=c["key"],
                chunk_id=uuid.UUID(c["chunk_id"]),
                document_id=uuid.UUID(c["document_id"]),
                source_organization=c["organization"],
                title=c["title"],
                url=c["url"],
                excerpt=c["excerpt"],
                review_status=c["review_status"],
                evidence_category=c.get("evidence_category"),
                retrieval_rank=c.get("rank"),
                rerank_score=c.get("rerank_score"),
            )
        )
    final_v = interp.get("final_verification", {})
    analysis.status = "completed"
    analysis.interpretation = view
    analysis.education = education.as_dict()
    analysis.verification_report = final_v
    analysis.generation_mode = interp.get("mode")
    analysis.provider = interp.get("provider")
    analysis.model = interp.get("model")
    analysis.prompt_version = interp.get("prompt_version")
    analysis.knowledge_version = retrieval.get("knowledge_version")
    analysis.embedding_model = retrieval.get("embedding_model")
    analysis.reranker_model = retrieval.get("reranker_model")
    analysis.requires_professional_review = bool(final_v.get("requires_professional_review"))
    analysis.is_demo = analysis.is_demo or interp.get("mode") == "extractive"
    report.status = "analyzed"
    # Data minimisation: drop bulky intermediate copies once persisted in their final form.
    # raw_results (extracted rows, no free text beyond the row) are kept so that a context
    # update can re-run analysis from normalisation without re-reading the document.
    slim = {k: v for k, v in outputs.items() if k not in ("retrieval", "interpretation")}
    slim["retrieval_stats"] = retrieval.get("stats", [])
    slim["interpretation_meta"] = {k: interp.get(k) for k in ("mode", "provider", "model", "prompt_version", "attempts")}
    job.stage_outputs = slim


STAGE_FUNCS = {
    "validate": stage_validate,
    "extract": stage_extract,
    "verify_extraction": stage_verify_extraction,
    "normalize": stage_normalize,
    "retrieve": stage_retrieve,
    "interpret": stage_interpret,
    "verify_claims": stage_verify_claims,
    "finalize": stage_finalize,
}


def run_stage(job_id: uuid.UUID, stage: str | None = None, actor: str = "worker") -> StageResult:
    """Run one stage. Raises TransientProcessingError for retryable failures."""
    with service_session() as s:
        job = s.execute(select(ReportAnalysisJob).where(ReportAnalysisJob.id == job_id).with_for_update()).scalar_one_or_none()
        if job is None:
            raise PermanentProcessingError("job_not_found", "Job not found.")
        if job.status in ("completed", "failed", "cancelled", "requires_clarification"):
            return StageResult(str(job.id), job.current_stage, "noop", None, job.status, job.preliminary_urgency)
        stage = stage or job.current_stage
        if stage != job.current_stage:
            # n8n may retry a stage that already finished; treat as idempotent no-op.
            return StageResult(str(job.id), stage, "noop", job.current_stage, job.status, job.preliminary_urgency)
        report = s.get(Report, job.report_id)
        if report is None:
            job.status = "cancelled"
            job.error_code = "report_deleted"
            return StageResult(str(job.id), stage, "failed", None, job.status)
        job.status = "processing"
        job.heartbeat_at = _now()
        started = time.perf_counter()
        _mark(job, stage, "running", started_at=_now().isoformat())
        s.flush()
        try:
            if stage == "safety":
                proceed = stage_safety(s, job, report)
            else:
                STAGE_FUNCS[stage](s, job, report)
                proceed = True
        except PermanentProcessingError as exc:
            s.rollback()
            _fail(job_id, exc.code, exc.user_message, stage)
            return StageResult(str(job_id), stage, "failed", None, "failed")
        duration = round((time.perf_counter() - started) * 1000)
        _mark(job, stage, "done", finished_at=_now().isoformat(), duration_ms=duration)
        if not proceed:
            job.status = "requires_clarification"
            report.status = "requires_clarification"
            job.current_stage = "normalize"
            audit.record(
                s,
                "analysis.clarification_requested",
                user_id=report.user_id,
                actor=actor,
                resource_type="job",
                resource_id=job.id,
                metadata={"count": len(job.clarification_items)},
            )
            return StageResult(str(job.id), stage, "paused", None, job.status, job.preliminary_urgency)
        nxt = _next(stage)
        if nxt is None:
            job.status = "completed"
            job.completed_at = _now()
            job.current_stage = "done"
            audit.record(
                s,
                "analysis.completed",
                user_id=report.user_id,
                actor=actor,
                resource_type="job",
                resource_id=job.id,
                metadata={"urgency": job.preliminary_urgency},
            )
            return StageResult(str(job.id), stage, "completed", None, job.status, job.preliminary_urgency)
        job.current_stage = nxt
        job.attempt = 0
        return StageResult(str(job.id), stage, "done", nxt, job.status, job.preliminary_urgency)


def _fail(job_id: uuid.UUID, code: str, message: str, stage: str) -> None:
    with service_session() as s:
        job = s.get(ReportAnalysisJob, job_id)
        if job is None:
            return
        job.status = "failed"
        job.error_code = code
        job.error_message = message[:300]
        _mark(job, stage, "failed", error_code=code, finished_at=_now().isoformat())
        report = s.get(Report, job.report_id)
        if report is not None:
            report.status = "failed"
            # A preliminary safety assessment (if any) remains visible; mark it as such.
            analysis = s.execute(select(ReportAnalysis).where(ReportAnalysis.job_id == job.id)).scalar_one_or_none()
            if analysis is not None and analysis.status == "preliminary":
                analysis.status = "failed_safe"
        audit.record(
            s,
            "analysis.failed",
            user_id=job.user_id,
            actor="system",
            resource_type="job",
            resource_id=job.id,
            metadata={"error_code": code, "stage": stage},
        )
    log.warning("job failed", fields={"job_id": str(job_id), "error_code": code, "stage": stage})


def fail_job(job_id: uuid.UUID, code: str, message: str) -> None:
    with service_session() as s:
        job = s.get(ReportAnalysisJob, job_id)
        stage = job.current_stage if job else "unknown"
    _fail(job_id, code, message, stage)


def run_to_completion(job_id: uuid.UUID, actor: str = "worker") -> StageResult:
    """Run stages sequentially (used by the worker and tests)."""
    result = StageResult(str(job_id), "", "noop", None, "queued")
    while True:
        result = run_stage(job_id, actor=actor)
        if result.status in ("paused", "completed", "failed", "noop") or result.next_stage is None:
            return result
