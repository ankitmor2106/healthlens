"""Composition of the final, display-ready analysis document stored on report_analyses."""

from __future__ import annotations

from typing import Any

from app.ai.schemas import InterpretationDraft
from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.units import display_unit
from app.core.config import get_settings
from app.education.engine import EDU_CATEGORY_LABELS, EducationPlan
from app.models.tables import Report
from app.schemas.domain import NormalizedResult, PatientContext, SafetyAssessment

VIEW_VERSION = "view-2026.11-1"

_COMPARISON_LABEL = {
    "en": {
        "above_range": "Above range",
        "below_range": "Below range",
        "within_range": "Within range",
        "no_reference": "No reference interval",
        "not_numeric": "Not numeric",
        "qualitative": "Qualitative",
        "unknown": "Not assessed",
    },
    "hi": {
        "above_range": "सीमा से अधिक",
        "below_range": "सीमा से कम",
        "within_range": "सीमा के भीतर",
        "no_reference": "संदर्भ सीमा नहीं",
        "not_numeric": "संख्यात्मक नहीं",
        "qualitative": "गुणात्मक",
        "unknown": "आकलन नहीं",
    },
}


def compose_view(
    *,
    report: Report,
    results: list[NormalizedResult],
    safety: SafetyAssessment,
    draft: InterpretationDraft,
    interp: dict[str, Any],
    evidence: list[dict[str, Any]],
    education: EducationPlan,
    normalize_out: dict[str, Any],
    context: PatientContext,
) -> dict[str, Any]:
    catalog = get_catalog()
    lang = safety.language
    fmap: dict[str, str] = interp.get("findings_map", {})
    rev = {v: k for k, v in fmap.items()}
    translated = (interp.get("translation") or {}).get("content") if lang != "en" else None
    content = InterpretationDraft.model_validate(translated) if translated else draft
    used_keys: set[str] = set()

    def keys(ids: list[str]) -> list[str]:
        used_keys.update(ids)
        return ids

    test_expl = {t.result_id: t for t in content.test_explanations}
    rows = []
    for r in results:
        sid = rev.get(r.id or "")
        expl = test_expl.get(sid) if sid else None
        analyte = catalog.analytes.get(r.analyte_code or "")
        rows.append(
            {
                "id": r.id,
                "short_id": sid,
                "analyte_code": r.analyte_code,
                "name": analyte.name(lang) if analyte else r.original_name,
                "original_name": r.original_name,
                "category": r.category,
                "loinc": r.loinc_code,
                "value": r.raw_value_text,
                "value_numeric": r.value_numeric,
                "operator": r.value_operator,
                "unit": r.unit_original or display_unit(r.unit_normalized),
                "value_normalized": r.value_normalized,
                "unit_normalized": display_unit(r.unit_normalized),
                "reference_interval": r.reference_range_text,
                "ref_low": r.ref_low,
                "ref_high": r.ref_high,
                "comparison": r.interpretation,
                "comparison_label": _COMPARISON_LABEL.get(lang, _COMPARISON_LABEL["en"]).get(r.interpretation, r.interpretation),
                "lab_flag": r.lab_flag,
                "verification_status": r.verification_status,
                "is_calculated": r.is_calculated,
                "calculation": r.calculation,
                "page_number": r.page_number,
                "bbox": r.bbox,
                "explanation": expl.explanation if expl else None,
                "evidence_keys": keys(expl.evidence_ids) if expl else [],
                "notes": [n.get("detail") for n in r.verification_notes if n.get("detail")][:4],
                "issues": [s.get("detail") for s in r.ocr_suspicions if s.get("detail")][:4],
            }
        )

    important = []
    for f in content.important_findings:
        refs = f.result_ids
        analyte = next((r.analyte_code for r in results if r.id and rev.get(r.id) in refs), None)
        important.append(
            {
                "type": "abnormal_value",
                "title": f.title,
                "explanation": f.explanation,
                "result_refs": refs,
                "analyte_code": analyte,
                "evidence_keys": keys(f.evidence_ids),
                "evidence_status": "supported" if f.evidence_ids else "insufficient",
            }
        )
    for reason in safety.reasons:
        if reason.kind == "value_rule":
            important.insert(
                0,
                {
                    "type": "critical_value" if reason.urgency.value == "potential_emergency" else "abnormal_value",
                    "title": reason.message,
                    "explanation": reason.value_display,
                    "result_refs": [],
                    "analyte_code": reason.analyte_code,
                    "evidence_keys": [],
                    "evidence_status": "not_required",
                },
            )
    for inc in normalize_out.get("inconsistencies", []):
        important.append(
            {
                "type": "inconsistency",
                "title": inc["message"],
                "explanation": None,
                "result_refs": [],
                "analyte_code": None,
                "evidence_keys": [],
                "evidence_status": "not_required",
            }
        )

    relationships = [
        {"result_refs": x.result_ids, "explanation": x.explanation, "evidence_keys": keys(x.evidence_ids)} for x in content.relationships
    ]
    significance = [{"statement": x.statement, "evidence_keys": keys(x.evidence_ids)} for x in content.possible_significance]
    follow_up = [{"text": x.text, "evidence_keys": keys(x.evidence_ids)} for x in content.follow_up_guidance]
    for section in education.sections.values():
        for item in section:
            keys([c["key"] for c in item.get("citations", [])])
    citations = []
    for e in evidence:
        if e["key"] not in used_keys:
            continue
        citations.append(
            {
                "key": e["key"],
                "chunk_id": e["chunk_id"],
                "document_id": e["document_id"],
                "title": e["title"],
                "section": e.get("heading"),
                "organization": e["organization"],
                "url": e["url"],
                "excerpt": e["content"][:600],
                "review_status": e["review_status"],
                "evidence_category": e["evidence_category"],
                "authority_tier": e["authority_tier"],
                "last_reviewed": e.get("last_reviewed_date"),
                "rank": e.get("best_rank"),
                "rerank_score": e.get("rerank_score"),
            }
        )
    settings = get_settings()
    final_v = interp.get("final_verification", {})
    labels = EDU_CATEGORY_LABELS.get(lang, EDU_CATEGORY_LABELS["en"])
    return {
        "view_version": VIEW_VERSION,
        "language": lang,
        "report": {
            "id": str(report.id),
            "display_name": report.display_name,
            "report_type": report.report_type,
            "report_date": report.report_date.isoformat() if report.report_date else None,
            "lab_name": report.lab_name,
            "extraction_method": report.extraction_method,
            "page_count": report.page_count,
        },
        "generation": {
            "mode": interp.get("mode"),
            "provider": interp.get("provider"),
            "model": interp.get("model"),
            "is_demo": settings.demo_mode or interp.get("mode") == "extractive",
            "translation_status": (interp.get("translation") or {}).get("review_status") if lang != "en" else None,
            "translation_unavailable": lang != "en" and interp.get("mode") == "llm" and not interp.get("translation"),
        },
        "summary": {"overall": content.overall_summary, "plain_language": content.plain_language_explanation},
        "next_action": safety.recommended_action,
        "important_findings": important,
        "results": rows,
        "relationships": relationships,
        "possible_significance": significance,
        "follow_up": follow_up,
        "education_labels": labels,
        "questions_for_clinician": content.questions_for_clinician,
        "missing_information": sorted(set(content.missing_information) | set(safety.missing_information)),
        "limitations": list(dict.fromkeys(content.limitations + safety.limitations)),
        "citations": citations,
        "verification": {
            k: final_v.get(k)
            for k in (
                "statements_checked",
                "statements_removed",
                "removal_rate",
                "invalid_citations",
                "contradictions",
                "prohibited_hits",
                "requires_professional_review",
                "evidence_not_in_index",
            )
        },
        "context_used": {
            "age_years": context.age_years,
            "sex": context.sex,
            "pregnancy_status": context.pregnancy_status,
            "report_age_days": context.report_age_days,
        },
    }
