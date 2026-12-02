"""Clinical safety and urgency assessment engine.

Runs entirely outside the LLM using version-controlled rules (``knowledge_base/clinical_rules``).
It never lowers urgency because of missing data: uncertainty produces "unable to assess",
and a verified emergency finding always wins. Laboratory reference intervals are never used as
emergency thresholds; only explicit rules are.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.clinical_engine.catalog import Catalog, get_catalog
from app.clinical_engine.messages import action_text, emergency_instructions, headline_text, t
from app.core.config import get_settings
from app.schemas.domain import (
    URGENCY_STATE_NUMBER,
    ClarificationItem,
    NormalizedResult,
    PatientContext,
    RuleEvaluation,
    SafetyAssessment,
    SafetyReason,
    Urgency,
    max_urgency,
)

_OPS = {"lt", "le", "gt", "ge"}


@dataclass(frozen=True, slots=True)
class ValueRule:
    id: str
    name: str
    analytes: tuple[str, ...]
    operator: str
    threshold: float
    urgency: Urgency
    population: str
    message: dict[str, str]
    version: int = 1


@dataclass(slots=True)
class RuleSet:
    version: str
    review_status: str
    source_reference: str
    value_rules: list[ValueRule]
    symptoms: dict[str, dict[str, str]]
    symptom_urgency: Urgency
    context_rules: list[dict[str, Any]]
    report_age: dict[str, Any]
    raw: dict[str, Any] = field(default_factory=dict)


def load_rules(path: Path, catalog: Catalog) -> RuleSet:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules: list[ValueRule] = []
    seen: set[str] = set()
    for item in data.get("value_rules", []):
        analytes = tuple(item.get("analytes") or [item["analyte"]])
        for code in analytes:
            if code not in catalog.analytes:
                raise ValueError(f"rule {item['id']} references unknown analyte {code}")
        if item["operator"] not in _OPS:
            raise ValueError(f"rule {item['id']} has invalid operator")
        if item["id"] in seen:
            raise ValueError(f"duplicate rule id {item['id']}")
        seen.add(item["id"])
        rules.append(
            ValueRule(
                id=item["id"],
                name=item["name"],
                analytes=analytes,
                operator=item["operator"],
                threshold=float(item["threshold"]),
                urgency=Urgency(item["urgency"]),
                population=item.get("population", "adult"),
                message=item["message"],
                version=int(item.get("version", 1)),
            )
        )
    sym = data.get("symptom_rules", {})
    return RuleSet(
        version=str(data["ruleset_version"]),
        review_status=str(data["review_status"]),
        source_reference=str(data.get("source_reference", "")),
        value_rules=rules,
        symptoms=sym.get("symptoms", {}),
        symptom_urgency=Urgency(sym.get("urgency", "potential_emergency")),
        context_rules=data.get("context_rules", []),
        report_age=data.get("report_age_rules", {}),
        raw=data,
    )


@lru_cache(maxsize=1)
def get_rules() -> RuleSet:
    settings = get_settings()
    return load_rules(settings.kb_path(settings.clinical_rules_file), get_catalog())


def _value_interval(r: NormalizedResult, value: float) -> tuple[float, float, bool, bool]:
    """Interval [lo, hi] containing the true value, with open/closed flags."""
    op = r.value_operator
    if op == "<":
        return -math.inf, value, False, False
    if op == "<=":
        return -math.inf, value, False, True
    if op == ">":
        return value, math.inf, False, False
    if op == ">=":
        return value, math.inf, True, False
    return value, value, True, True


def condition_status(r: NormalizedResult, value: float, operator: str, threshold: float) -> str:
    """'definite' | 'possible' | 'no' for value-vs-threshold given the result's operator."""
    lo, hi, lo_closed, hi_closed = _value_interval(r, value)
    if operator in ("lt", "le"):

        def sat(x: float) -> bool:
            return x < threshold if operator == "lt" else x <= threshold

        if sat(hi) and (hi_closed or hi <= threshold):
            return "definite"
        if lo == -math.inf or sat(lo):
            return "possible"
        return "no"

    def sat_g(x: float) -> bool:
        return x > threshold if operator == "gt" else x >= threshold

    if sat_g(lo) and (lo_closed or lo >= threshold):
        return "definite"
    if hi == math.inf or sat_g(hi):
        return "possible"
    return "no"


def _display_value(raw: str) -> str:
    """Value as printed, without a trailing laboratory flag (H/L/*), for clarification prompts."""
    import re

    return re.sub(r"\s*\(?(HH|LL|H|L)\)?\*?$", "", raw.strip()) or raw


def _fmt(r: NormalizedResult, value: float | None = None) -> str:
    v = value if value is not None else r.value_normalized
    op = "" if r.value_operator in (None, "=") else r.value_operator
    unit = r.unit_normalized or r.unit_original or ""
    return f"{op}{v:g} {unit}".strip() if v is not None else r.raw_value_text


def _candidate_value(r: NormalizedResult, catalog: Catalog) -> float | None:
    """Best available numeric reading for an untrusted result (for safety escalation only)."""
    if r.value_normalized is not None:
        return r.value_normalized
    if r.value_numeric is not None and r.analyte_code:
        analyte = catalog.analytes.get(r.analyte_code)
        from decimal import Decimal

        if analyte is not None and not catalog.implausible(analyte, Decimal(str(r.value_numeric))):
            return r.value_numeric  # unit unreadable: assume canonical for escalation only
    for s in r.ocr_suspicions:
        cand = s.get("candidate")
        if cand and r.analyte_code:
            analyte = catalog.analytes.get(r.analyte_code)
            if analyte is None:
                continue
            from decimal import Decimal

            conv = catalog.convert(analyte, Decimal(cand), r.unit_original) if r.unit_original else None
            return float(conv[0]) if conv else float(cand)
    return None


def assess(
    results: list[NormalizedResult],
    context: PatientContext,
    *,
    report_type: str,
    language: str = "en",
    rules: RuleSet | None = None,
    catalog: Catalog | None = None,
) -> SafetyAssessment:
    settings = get_settings()
    rules = rules or get_rules()
    catalog = catalog or get_catalog()
    lang = language if language in ("en", "hi") else "en"
    reasons: list[SafetyReason] = []
    evaluations: list[RuleEvaluation] = []
    unverified: list[ClarificationItem] = []
    limitations: list[str] = []
    missing: list[str] = []
    levels: list[Urgency] = []

    is_pediatric = context.age_years is not None and context.age_years < 18
    is_old = (
        context.report_age_days is not None
        and context.report_age_days > settings.recent_report_days
        and context.results_are_current is not True
    )

    # ---- 1. Emergency symptoms (always evaluated; never suppressed by other failures) ----
    for code in context.symptoms:
        if code in rules.symptoms:
            reasons.append(
                SafetyReason(
                    rule_id=f"symptom.{code}",
                    urgency=rules.symptom_urgency,
                    kind="symptom",
                    message=t("symptom_reason", lang, symptom=rules.symptoms[code].get(lang) or rules.symptoms[code]["en"]),
                )
            )
            evaluations.append(
                RuleEvaluation(
                    rule_id=f"symptom.{code}", rule_version=1, triggered=True, urgency=rules.symptom_urgency, inputs={"symptom": code}
                )
            )
            levels.append(rules.symptom_urgency)

    # ---- 2. Value rules on trusted results; uncertain readings escalate to "unable to assess"
    by_analyte: dict[str, list[NormalizedResult]] = {}
    for r in results:
        if r.analyte_code:
            by_analyte.setdefault(r.analyte_code, []).append(r)

    for rule in rules.value_rules:
        applicable = rule.population == "any" or (rule.population == "adult" and not is_pediatric)
        for code in rule.analytes:
            for r in by_analyte.get(code, []):
                if not applicable:
                    evaluations.append(
                        RuleEvaluation(
                            rule_id=rule.id,
                            rule_version=rule.version,
                            triggered=False,
                            result_id=r.id,
                            explanation="not applicable to this population",
                        )
                    )
                    continue
                if r.unit_normalized is None and r.value_normalized is None and r.is_trusted:
                    continue
                if r.is_trusted and r.value_normalized is not None:
                    status = condition_status(r, r.value_normalized, rule.operator, rule.threshold)
                    triggered = status == "definite"
                    evaluations.append(
                        RuleEvaluation(
                            rule_id=rule.id,
                            rule_version=rule.version,
                            triggered=triggered,
                            urgency=rule.urgency if triggered else None,
                            result_id=r.id,
                            inputs={
                                "analyte": code,
                                "value": r.value_normalized,
                                "operator": r.value_operator or "=",
                                "unit": r.unit_normalized,
                                "threshold": rule.threshold,
                                "rule_operator": rule.operator,
                            },
                        )
                    )
                    if triggered:
                        level = rule.urgency
                        msg = rule.message.get(lang) or rule.message["en"]
                        if is_old and level == Urgency.potential_emergency:
                            level = Urgency(rules.report_age.get("critical_in_old_report_urgency", "urgent_review"))
                        reasons.append(
                            SafetyReason(
                                rule_id=rule.id,
                                rule_version=rule.version,
                                urgency=level,
                                message=msg,
                                result_id=r.id,
                                analyte_code=code,
                                value_display=_fmt(r),
                                kind="value_rule",
                            )
                        )
                        levels.append(level)
                    elif status == "possible" and rule.urgency in (Urgency.potential_emergency, Urgency.urgent_review):
                        unverified.append(
                            ClarificationItem(
                                id=f"bound:{r.id or code}:{rule.id}",
                                kind="confirm_value",
                                result_id=r.id,
                                analyte_code=code,
                                test_name=r.original_name,
                                read_value=_display_value(r.raw_value_text),
                                unit=r.unit_original,
                                page_number=r.page_number,
                                safety_relevant=True,
                                reason=t("bound_uncertain", lang),
                            )
                        )
                else:
                    cand = _candidate_value(r, catalog)
                    if cand is None:
                        if r.safety_relevant:
                            unverified.append(
                                ClarificationItem(
                                    id=f"unreadable:{r.id or code}",
                                    kind="confirm_value",
                                    result_id=r.id,
                                    analyte_code=code,
                                    test_name=r.original_name,
                                    read_value=_display_value(r.raw_value_text),
                                    unit=r.unit_original,
                                    page_number=r.page_number,
                                    safety_relevant=True,
                                    reason=t("unreadable_safety_value", lang),
                                )
                            )
                        continue
                    status = condition_status(r, cand, rule.operator, rule.threshold)
                    if status != "no" and rule.urgency in (Urgency.potential_emergency, Urgency.urgent_review):
                        evaluations.append(
                            RuleEvaluation(
                                rule_id=rule.id,
                                rule_version=rule.version,
                                triggered=False,
                                result_id=r.id,
                                inputs={"analyte": code, "candidate_value": cand, "threshold": rule.threshold},
                                explanation="possible trigger on an unverified reading",
                            )
                        )
                        unverified.append(
                            ClarificationItem(
                                id=f"unverified:{r.id or code}:{rule.id}",
                                kind="confirm_value",
                                result_id=r.id,
                                analyte_code=code,
                                test_name=r.original_name,
                                read_value=_display_value(r.raw_value_text),
                                candidate_value=f"{cand:g}",
                                unit=r.unit_original,
                                page_number=r.page_number,
                                safety_relevant=True,
                                reason=t("unverified_possible_critical", lang),
                            )
                        )

    # Any other untrusted safety-relevant reading (e.g. implausible value, flag mismatch) also
    # prevents a reliable assessment until it is confirmed.
    for r in results:
        contradictory = any(x.get("type") == "consistency_check" for x in r.ocr_suspicions)
        if (
            r.analyte_code
            and (r.safety_relevant or contradictory)
            and not r.is_trusted
            and r.verification_status != "excluded"
            and not r.is_calculated
        ):
            unverified.append(
                ClarificationItem(
                    id=f"untrusted:{r.id or r.analyte_code}",
                    kind="confirm_value",
                    result_id=r.id,
                    analyte_code=r.analyte_code,
                    test_name=r.original_name,
                    read_value=_display_value(r.raw_value_text),
                    candidate_value=next((s.get("candidate") for s in r.ocr_suspicions if s.get("candidate")), None),
                    unit=r.unit_original,
                    page_number=r.page_number,
                    safety_relevant=True,
                    reason=t("unreadable_safety_value", lang),
                )
            )

    # De-duplicate clarification items per result.
    seen_ids: set[str] = set()
    deduped: list[ClarificationItem] = []
    for item in unverified:
        key = item.result_id or item.id
        if key not in seen_ids:
            seen_ids.add(key)
            deduped.append(item)
    unverified = deduped
    if unverified:
        levels.append(Urgency.unable_to_assess)
        reasons.append(
            SafetyReason(
                rule_id="verification.safety_value",
                urgency=Urgency.unable_to_assess,
                kind="verification",
                message=t("unverified_reason", lang, count=len(unverified)),
            )
        )

    # ---- 3. Coverage: is there enough reliable data to say anything? ----
    supported = [r for r in results if r.analyte_code and not r.is_calculated]
    trusted = [r for r in supported if r.is_trusted]
    if report_type in ("unsupported", "unknown") or not supported:
        levels.append(Urgency.unable_to_assess)
        reasons.append(
            SafetyReason(
                rule_id="coverage.unsupported", urgency=Urgency.unable_to_assess, kind="coverage", message=t("unsupported_report", lang)
            )
        )
    elif len(trusted) < max(1, math.ceil(0.5 * len(supported))):
        levels.append(Urgency.unable_to_assess)
        reasons.append(
            SafetyReason(
                rule_id="coverage.low_verification", urgency=Urgency.unable_to_assess, kind="coverage", message=t("low_verification", lang)
            )
        )
    else:
        comparable = [r for r in trusted if r.interpretation in ("within_range", "above_range", "below_range")]
        abnormal = [r for r in trusted if r.is_abnormal]
        if abnormal:
            levels.append(Urgency.non_emergency_review)
            names = ", ".join(sorted({r.normalized_name or r.original_name for r in abnormal})[:6])
            reasons.append(
                SafetyReason(
                    rule_id="reference.out_of_range",
                    urgency=Urgency.non_emergency_review,
                    kind="coverage",
                    message=t("out_of_range_reason", lang, names=names),
                )
            )
        elif not comparable:
            levels.append(Urgency.unable_to_assess)
            reasons.append(
                SafetyReason(
                    rule_id="reference.missing",
                    urgency=Urgency.unable_to_assess,
                    kind="coverage",
                    message=t("no_reference_intervals", lang),
                )
            )
        else:
            levels.append(Urgency.lower_apparent_urgency)
        uncomparable = [r for r in trusted if r.interpretation == "no_reference" and not r.is_calculated]
        if uncomparable:
            limitations.append(t("some_without_reference", lang, count=len(uncomparable)))
        untrusted_other = [r for r in supported if not r.is_trusted and not r.safety_relevant and r.verification_status != "excluded"]
        if untrusted_other:
            limitations.append(t("unverified_minor", lang, count=len(untrusted_other)))

    # ---- 4. Context rules ----
    present_categories = {r.category for r in results if r.category}
    for rule in rules.context_rules:
        cond = rule.get("applies_when", {})
        applies = False
        if "pregnancy_status" in cond and context.pregnancy_status == cond["pregnancy_status"]:
            applies = bool(present_categories & set(rule.get("categories", [])))
        if "max_age_years" in cond and context.age_years is not None and context.age_years <= cond["max_age_years"]:
            applies = True
        evaluations.append(RuleEvaluation(rule_id=rule["id"], rule_version=int(rule.get("version", 1)), triggered=applies))
        if not applies:
            continue
        msg = rule["message"].get(lang) or rule["message"]["en"]
        if "forced_urgency" in rule:
            lvl = Urgency(rule["forced_urgency"])
        else:
            lvl = Urgency(rule.get("minimum_urgency", "non_emergency_review"))
        levels.append(lvl)
        reasons.append(SafetyReason(rule_id=rule["id"], urgency=lvl, kind="context", message=msg))

    # ---- 5. Report age ----
    if is_old and rules.report_age:
        msg_tpl = rules.report_age["message"].get(lang) or rules.report_age["message"]["en"]
        limitations.append(msg_tpl.format(days=context.report_age_days, emergency_number=settings.emergency_number))
    if context.report_date is None:
        limitations.append(t("report_date_unknown", lang))

    # ---- 6. Missing context ----
    if context.age_years is None:
        missing.append(t("missing_age", lang))
    if context.sex is None:
        missing.append(t("missing_sex", lang))
    if context.sex == "female" and context.pregnancy_status == "unknown" and present_categories & {"glucose", "thyroid", "cbc"}:
        missing.append(t("missing_pregnancy", lang))
    if not context.symptom_check_completed:
        limitations.append(t("symptoms_not_assessed", lang))

    urgency = max_urgency(*levels)
    if is_pediatric and urgency != Urgency.potential_emergency:
        urgency = max_urgency(urgency, Urgency.unable_to_assess)
    reasons.sort(
        key=lambda r: {
            "potential_emergency": 0,
            "urgent_review": 1,
            "unable_to_assess": 2,
            "non_emergency_review": 3,
            "lower_apparent_urgency": 4,
        }[r.urgency.value]
    )
    limitations.append(t("demo_rules_limitation", lang))

    recommended_action = action_text(urgency, lang)
    if urgency == Urgency.unable_to_assess and (report_type in ("unsupported", "unknown") or not supported):
        recommended_action = t("unsupported_report_action", lang)

    return SafetyAssessment(
        urgency=urgency,
        state_number=URGENCY_STATE_NUMBER[urgency],
        reasons=reasons,
        evaluations=evaluations,
        recommended_action=recommended_action,
        headline=headline_text(urgency, lang),
        emergency_instructions=emergency_instructions(lang) if urgency == Urgency.potential_emergency else [],
        offer_facility_search=urgency in (Urgency.potential_emergency, Urgency.urgent_review),
        facility_search_type={"potential_emergency": "emergency", "urgent_review": "urgent_care"}.get(urgency.value),
        unverified_safety_values=unverified,
        limitations=limitations,
        missing_information=missing,
        symptom_check_recommended=not context.symptom_check_completed,
        ruleset_version=rules.version,
        rules_review_status=rules.review_status,
        language=lang,
    )
