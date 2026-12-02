"""AI medical interpretation engine.

Pipeline: verified findings + retrieved evidence + safety output → provider (LLM or
evidence-extractive composer) → schema validation (bounded retries) → independent claim
verification → at most one regeneration with feedback → optional verified translation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.ai import extractive
from app.ai.prompts import (
    PROMPT_VERSION,
    DOCUMENT_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    TRANSLATION_PROMPT_VERSION,
    TRANSLATION_SYSTEM_PROMPT,
    build_user_payload,
)
from app.ai.schemas import INTERPRETATION_JSON_SCHEMA, InterpretationDraft
from app.clinical_engine.catalog import Catalog
from app.clinical_engine.units import display_unit
from app.core.config import get_settings
from app.core.errors import PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger
from app.schemas.domain import NormalizedResult, PatientContext, SafetyAssessment
from app.medical_rag.text import detect_tests
from app.verification.engine import ClaimVerifier, VerificationReport, verify_draft

log = get_logger(__name__)


@dataclass(slots=True)
class InterpretationOutcome:
    draft: InterpretationDraft
    verification: VerificationReport
    generation_mode: str
    provider: str
    model: str
    prompt_version: str
    attempts: int
    findings_map: dict[str, str]  # short id -> result id
    evidence_map: dict[str, str]  # short id -> chunk id
    translation: dict[str, Any] | None = None
    usage: list[dict[str, Any]] = field(default_factory=list)


def findings_payload(results: list[NormalizedResult], catalog: Catalog) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Structured, de-identified findings. Only trusted, catalogue-recognised results are sent;
    names come from the catalogue (never raw OCR text) to block prompt injection via the document."""
    out: list[dict[str, Any]] = []
    mapping: dict[str, str] = {}
    trusted = [r for r in results if r.is_trusted and r.analyte_code and (r.value_numeric is not None or r.qualitative_value)]
    for i, r in enumerate(trusted, start=1):
        sid = f"R{i}"
        mapping[sid] = r.id or sid
        analyte = catalog.analytes[r.analyte_code]  # type: ignore[index]
        unit = r.unit_original or r.unit_normalized
        out.append(
            {
                "result_id": sid,
                "analyte": r.analyte_code,
                "test": analyte.name("en"),
                "aliases": [a for a in analyte.aliases if len(a) <= 6][:3],
                "value": (r.value_operator if r.value_operator not in (None, "=") else "")
                + (r.raw_value_text.split()[0].rstrip("*") if r.value_numeric is not None else (r.qualitative_value or "")),
                "unit": display_unit(r.unit_normalized) if (not r.unit_original and r.unit_normalized) else (unit or ""),
                "unit_normalized": r.unit_normalized,
                "value_numeric": r.value_numeric,
                "value_normalized": r.value_normalized,
                "reference_interval": r.reference_range_text or "not provided",
                "ref_low": r.ref_low,
                "ref_high": r.ref_high,
                "comparison": r.interpretation,
                "lab_flag": r.lab_flag,
                "calculated": r.is_calculated,
                "formula": (r.calculation or {}).get("name"),
                "calculation_inputs": (r.calculation or {}).get("inputs"),
            }
        )
    return out, mapping


def evidence_payload(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"id": e["key"], "source": e["organization"], "title": e["title"], "section": e.get("heading"), "text": e["content"][:2200]}
        for e in evidence
    ]


def _parse(text: str) -> InterpretationDraft:
    data = json.loads(text)
    return InterpretationDraft.model_validate(data)


def _feedback(report: VerificationReport) -> str:
    reasons: dict[str, int] = {}
    for r in report.removals:
        reasons[r.reason] = reasons.get(r.reason, 0) + 1
    parts = [f"{n} statement(s) removed for {reason}" for reason, n in reasons.items()]
    return (
        "A previous draft failed verification: "
        + "; ".join(parts)
        + ". Cite only the provided evidence ids, restate values exactly, mention only listed tests, and leave out unsupported points."
    )


def interpret(
    *,
    results: list[NormalizedResult],
    context: PatientContext,
    safety: SafetyAssessment,
    evidence: list[dict[str, Any]],
    query_purposes: dict[str, str],
    query_tests: dict[str, list[str]],
    report_type: str,
    categories: list[str],
    language: str,
    catalog: Catalog,
    provider: Any,
    document_text: str | None = None,
) -> InterpretationOutcome:
    settings = get_settings()
    findings, fmap = findings_payload(results, catalog)
    emap = {e["key"]: e["chunk_id"] for e in evidence}
    excluded = sum(1 for r in results if r.analyte_code and not r.is_trusted and not r.is_calculated)
    findings_by_sid = {f["result_id"]: f for f in findings}
    evidence_by_key = {e["key"]: {"content": e["content"], "title": e["title"], "organization": e.get("organization", ""), "tests": e.get("associated_tests", [])} for e in evidence}
    if document_text:
        evidence_by_key["D1"] = {
            "content": document_text,
            "title": "Uploaded report text",
            "organization": "Uploaded report",
            "tests": sorted(detect_tests(document_text, catalog)),
        }

    def make_verifier() -> ClaimVerifier:
        extra = {settings.emergency_number, str(excluded)}
        return ClaimVerifier(
            findings=findings_by_sid, evidence=evidence_by_key, urgency=safety.urgency, catalog=catalog, extra_numbers=extra
        )

    if provider.generation_mode == "extractive":
        items = [
            extractive.EvidenceItem(
                key=e["key"],
                organization=e["organization"],
                title=e["title"],
                heading=e.get("heading"),
                content=e["content"],
                tests=e.get("associated_tests", []),
                query_ids=e.get("query_ids", []),
            )
            for e in evidence
        ]
        draft = extractive.compose(
            findings=findings,
            evidence=items,
            query_purposes=query_purposes,
            query_tests=query_tests,
            report_categories=[catalog.categories.get(c, {}).get(language, c) for c in categories],
            excluded_count=excluded,
            missing_information=safety.missing_information,
            language=language,
            document_text=document_text,
        )
        cleaned, report = verify_draft(draft, make_verifier())
        return InterpretationOutcome(
            cleaned, report, "extractive", "extractive", "evidence-extractive-composer", "extractive-2026.11-1", 1, fmap, emap
        )

    context_payload = {
        k: v
        for k, v in {
            "age_years": context.age_years,
            "sex": context.sex,
            "pregnancy_status": context.pregnancy_status,
            "known_conditions": context.known_conditions or None,
        }.items()
        if v not in (None, "unknown")
    }
    safety_payload = {
        "urgency": safety.urgency.value,
        "headline": safety.headline,
        "recommended_action": safety.recommended_action,
        "reasons": [r.message for r in safety.reasons],
        "missing_information": safety.missing_information,
    }
    feedback: str | None = None
    best: tuple[InterpretationDraft, VerificationReport] | None = None
    attempts = 0
    usage: list[dict[str, Any]] = []
    model_used = provider.model
    for round_no in range(2):  # initial generation + at most one regeneration
        user = build_user_payload(
            report_type=report_type,
            context=context_payload,
            findings=findings,
            safety=safety_payload,
            evidence=evidence_payload(evidence),
            excluded_count=excluded,
            document_text=document_text,
            feedback=feedback,
        )
        draft: InterpretationDraft | None = None
        last_error = ""
        for _ in range(settings.ai_max_retries + 1):
            attempts += 1
            system_prompt = DOCUMENT_SYSTEM_PROMPT if document_text else SYSTEM_PROMPT
            result = provider.generate_json(system=system_prompt, user=user, schema=INTERPRETATION_JSON_SCHEMA)
            usage.append(result.usage)
            model_used = result.model
            try:
                draft = _parse(result.text)
                break
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = type(exc).__name__
                log.warning("interpretation schema validation failed", fields={"attempt": attempts, "error": last_error})
        if draft is None:
            if best is not None:
                break
            raise PermanentProcessingError("ai_invalid_output", "The AI explanation could not be validated.")
        cleaned, report = verify_draft(draft, make_verifier())
        if best is None or report.removal_rate < best[1].removal_rate:
            best = (cleaned, report)
        if not (report.contradictions or report.prohibited_hits or report.removal_rate > 0.25) or round_no == 1:
            break
        feedback = _feedback(report)
    assert best is not None
    cleaned, report = best

    translation = None
    if language != "en":
        translation = translate_verified(cleaned, language, provider)
    return InterpretationOutcome(
        cleaned, report, "llm", provider.name, model_used, PROMPT_VERSION, attempts, fmap, emap, translation=translation, usage=usage
    )


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def translate_verified(draft: InterpretationDraft, language: str, provider: Any) -> dict[str, Any] | None:
    """Translate verified English content; reject the translation unless every string keeps
    exactly the same numbers and identifiers (meaning-preservation guard)."""
    source = draft.model_dump()
    try:
        result = provider.generate_json(
            system=TRANSLATION_SYSTEM_PROMPT,
            user=json.dumps({"target_language": language, "content": source}, ensure_ascii=False),
            schema=INTERPRETATION_JSON_SCHEMA,
        )
        translated = InterpretationDraft.model_validate(json.loads(result.text)).model_dump()
    except (TransientProcessingError, PermanentProcessingError, json.JSONDecodeError, ValidationError):
        return None

    def strings(obj: Any, path: str = "") -> dict[str, str]:
        out: dict[str, str] = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                out.update(strings(v, f"{path}.{k}"))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                out.update(strings(v, f"{path}[{i}]"))
        elif isinstance(obj, str):
            out[path] = obj
        return out

    src, dst = strings(source), strings(translated)
    if set(src) != set(dst):
        return None
    for key, text in src.items():
        if sorted(_NUM.findall(text)) != sorted(_NUM.findall(dst[key])):
            return None
        if key.endswith("evidence_ids") or "result_id" in key or key.endswith(".category"):
            if text != dst[key]:
                return None
    return {
        "language": language,
        "content": translated,
        "prompt_version": TRANSLATION_PROMPT_VERSION,
        "review_status": "machine_translated_pending_professional_review",
    }
