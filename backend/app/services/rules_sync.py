"""Synchronise version-controlled clinical rules (YAML) into the clinical_rules tables so
every evaluation references an auditable rule version."""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import select

from app.clinical_engine.safety import RuleSet, get_rules
from app.core.db import service_session
from app.models.tables import ClinicalRule, ClinicalRuleVersion


def _definition_hash(d: dict) -> str:  # type: ignore[type-arg]
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sync_rules(rules: RuleSet | None = None) -> int:
    rules = rules or get_rules()
    entries: list[tuple[str, str, str, str | None, dict, str]] = []  # type: ignore[type-arg]
    for r in rules.value_rules:
        rtype = "critical_value" if r.urgency.value == "potential_emergency" else "urgent_value"
        entries.append(
            (
                r.id,
                r.name,
                rtype,
                r.analytes[0],
                {
                    "analytes": list(r.analytes),
                    "operator": r.operator,
                    "threshold": r.threshold,
                    "urgency": r.urgency.value,
                    "message": r.message,
                },
                r.population,
            )
        )
    for code, label in rules.symptoms.items():
        entries.append(
            (
                f"symptom.{code}",
                label["en"],
                "symptom",
                None,
                {"symptom": code, "urgency": rules.symptom_urgency.value, "label": label},
                "any",
            )
        )
    for c in rules.context_rules:
        entries.append((c["id"], c["name"], "context", None, c, "any"))
    if rules.report_age:
        entries.append((rules.report_age.get("id", "age.old_report"), "Old report handling", "report_age", None, rules.report_age, "any"))
    changed = 0
    with service_session() as s:
        for rid, name, rtype, analyte, definition, population in entries:
            rule = s.get(ClinicalRule, rid)
            if rule is None:
                rule = ClinicalRule(id=rid, name=name, rule_type=rtype, analyte_code=analyte)
                s.add(rule)
                s.flush()
            latest = s.execute(
                select(ClinicalRuleVersion).where(ClinicalRuleVersion.rule_id == rid).order_by(ClinicalRuleVersion.version.desc()).limit(1)
            ).scalar_one_or_none()
            if (
                latest is not None
                and _definition_hash(latest.definition) == _definition_hash(definition)
                and latest.ruleset_version == rules.version
            ):
                continue
            version = (latest.version + 1) if latest else 1
            s.add(
                ClinicalRuleVersion(
                    rule_id=rid,
                    version=version,
                    ruleset_version=rules.version,
                    definition=definition,
                    source_reference=rules.source_reference[:1000],
                    population=population,
                    applicability="adults unless stated; laboratory reference intervals are not used as thresholds",
                    review_status=rules.review_status,
                    approved_by=None,
                    approved_at=None,
                )
            )
            rule.active_version = version
            changed += 1
    return changed
