"""Health education & precaution recommendations.

Starts from verified, evidence-cited education statements and applies deterministic
contraindication filters based on the person's findings and known conditions (e.g. never
surface generic "eat more potassium/protein/fluids" advice when kidney function is reduced).
Never prescribes medicines, supplements or doses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.ai.schemas import EducationItem, InterpretationDraft
from app.clinical_engine.safety import RuleSet
from app.schemas.domain import NormalizedResult, PatientContext, SafetyAssessment, Urgency

_SUPPLEMENT = re.compile(r"\b(supplement|tablet|capsule|pill|dose|dosage|\d+\s*(mg|mcg|iu))\b", re.I)
_FILTERS: list[tuple[str, re.Pattern[str]]] = [
    (
        "kidney",
        re.compile(
            r"\b(potassium[- ]rich|bananas?|oranges?|potatoes|high[- ]protein|more protein|drink (more|plenty of) (water|fluids)|salt substitutes?)\b",
            re.I,
        ),
    ),
    ("hyperkalemia", re.compile(r"\b(potassium[- ]rich|bananas?|oranges?|potatoes|coconut water|salt substitutes?)\b", re.I)),
    ("glycemia", re.compile(r"\b(fruit juice|sugary|sweets|honey|jaggery)\b(?!.*\b(limit|avoid|cut)\b)", re.I)),
    ("heart_failure", re.compile(r"\bdrink (more|plenty of) (water|fluids)\b", re.I)),
]

EDU_CATEGORY_LABELS = {
    "en": {
        "what_findings_mean": "What the findings mean",
        "discuss": "What to discuss with a healthcare professional",
        "precautions": "General precautions",
        "foods_to_consider": "Foods to consider",
        "foods_to_limit": "Foods to limit",
        "lifestyle": "Lifestyle considerations",
        "follow_up": "Follow-up considerations",
        "warning_signs": "Warning signs that need medical attention",
    },
    "hi": {
        "what_findings_mean": "परिणामों का क्या अर्थ है",
        "discuss": "स्वास्थ्य विशेषज्ञ से किन बातों पर चर्चा करें",
        "precautions": "सामान्य सावधानियाँ",
        "foods_to_consider": "विचार करने योग्य खाद्य पदार्थ",
        "foods_to_limit": "सीमित करने योग्य खाद्य पदार्थ",
        "lifestyle": "जीवनशैली संबंधी बातें",
        "follow_up": "आगे की जाँच संबंधी बातें",
        "warning_signs": "चेतावनी संकेत जिन पर चिकित्सा सहायता चाहिए",
    },
}


@dataclass(slots=True)
class EducationPlan:
    sections: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    suppressed: list[dict[str, str]] = field(default_factory=list)
    show_diet_lifestyle: bool = True
    note: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "sections": self.sections,
            "suppressed": self.suppressed,
            "show_diet_lifestyle": self.show_diet_lifestyle,
            "note": self.note,
        }


def _active_filters(results: list[NormalizedResult], ctx: PatientContext) -> set[str]:
    active: set[str] = set()
    trusted = {r.analyte_code: r for r in results if r.is_trusted and r.analyte_code}

    def direction(code: str) -> str | None:
        r = trusted.get(code)
        return {"above_range": "high", "below_range": "low"}.get(r.interpretation) if r else None

    egfr = trusted.get("egfr")
    if (
        direction("creatinine") == "high"
        or direction("urea") == "high"
        or (egfr and egfr.value_normalized is not None and egfr.value_normalized < 60)
    ):
        active.add("kidney")
    if direction("potassium") == "high":
        active.add("hyperkalemia")
    if direction("glucose_fasting") == "high" or direction("hba1c") == "high":
        active.add("glycemia")
    conditions = {c.lower() for c in ctx.known_conditions}
    if conditions & {"ckd", "chronic kidney disease", "kidney disease", "dialysis"}:
        active.add("kidney")
    if conditions & {"heart failure"}:
        active.add("heart_failure")
    if conditions & {"diabetes", "type 2 diabetes", "type 1 diabetes"}:
        active.add("glycemia")
    return active


def build_education(
    draft: InterpretationDraft,
    results: list[NormalizedResult],
    ctx: PatientContext,
    safety: SafetyAssessment,
    rules: RuleSet,
    language: str,
    citation_lookup: dict[str, dict[str, Any]],
) -> EducationPlan:
    lang = language if language in EDU_CATEGORY_LABELS else "en"
    plan = EducationPlan()
    filters = _active_filters(results, ctx)

    def cites(ids: list[str]) -> list[dict[str, Any]]:
        return [
            {"key": i, "title": citation_lookup[i]["title"], "organization": citation_lookup[i]["organization"]}
            for i in ids
            if i in citation_lookup
        ]

    # In emergencies, lifestyle advice is withheld so it cannot distract from seeking care.
    if safety.urgency in (Urgency.potential_emergency, Urgency.urgent_review):
        plan.show_diet_lifestyle = False
        plan.note = (
            "Diet and lifestyle information is hidden until you have been medically reviewed."
            if lang == "en"
            else "चिकित्सकीय जाँच होने तक आहार और जीवनशैली की जानकारी छिपाई गई है।"
        )

    plan.sections["what_findings_mean"] = [
        {"text": c.explanation, "title": c.title, "citations": cites(c.evidence_ids)} for c in draft.important_findings
    ] + [{"text": s.statement, "citations": cites(s.evidence_ids)} for s in draft.possible_significance]
    plan.sections["discuss"] = [{"text": q, "citations": []} for q in draft.questions_for_clinician]
    plan.sections["follow_up"] = [{"text": g.text, "citations": cites(g.evidence_ids)} for g in draft.follow_up_guidance]
    for cat in ("precautions", "foods_to_consider", "foods_to_limit", "lifestyle"):
        plan.sections[cat] = []
    item: EducationItem
    for item in draft.education:
        if _SUPPLEMENT.search(item.text):
            plan.suppressed.append({"reason": "medication_or_supplement", "category": item.category})
            continue
        blocked = next((name for name, rx in _FILTERS if name in filters and rx.search(item.text)), None)
        if blocked:
            plan.suppressed.append({"reason": f"contraindicated:{blocked}", "category": item.category})
            continue
        if not plan.show_diet_lifestyle and item.category in ("foods_to_consider", "foods_to_limit", "lifestyle"):
            continue
        cat = item.category if item.category in plan.sections else "precautions"
        if item.category == "follow_up":
            cat = "follow_up"
        plan.sections.setdefault(cat, []).append({"text": item.text, "citations": cites(item.evidence_ids)})
    if filters:
        plan.sections["precautions"].insert(
            0,
            {
                "text": (
                    "Some general diet advice (for example about potassium, protein or fluids) may not suit people with kidney, heart or blood-sugar conditions. Ask your doctor or a registered dietitian before changing your diet."
                    if lang == "en"
                    else "कुछ सामान्य आहार सलाह (जैसे पोटैशियम, प्रोटीन या तरल पदार्थ के बारे में) किडनी, हृदय या ब्लड शुगर की समस्या वाले लोगों के लिए उपयुक्त नहीं हो सकती। आहार बदलने से पहले अपने डॉक्टर या पंजीकृत आहार विशेषज्ञ से पूछें।"
                ),
                "citations": [],
                "kind": "deterministic_caution",
            },
        )
    plan.sections["warning_signs"] = [
        {"text": label.get(lang) or label["en"], "citations": [], "kind": "synthetic_demonstration_rule"}
        for label in rules.symptoms.values()
    ]
    return plan
