"""Health trend series for compatible measurements only.

A series contains values of one analyte expressed in one canonical unit and specimen. Values
that could not be converted to the canonical unit, unverified values and calculated values are
excluded rather than mixed in. No improvement/deterioration judgement is made.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.units import display_unit
from app.models.tables import ExtractedTestResult, Report


def trend_series(
    session: Session,
    user_id: uuid.UUID,
    analyte: str | None = None,
    language: str = "en",
    family_member_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    catalog = get_catalog()
    subject_filter = (
        Report.family_member_id == family_member_id
        if family_member_id is not None
        else and_(
            Report.family_member_id.is_(None),
            or_(
                Report.context["subject_is_account_holder"].astext.is_(None),
                Report.context["subject_is_account_holder"].astext == "true",
            ),
        )
    )
    q = (
        select(ExtractedTestResult, Report.report_date, Report.created_at, Report.display_name)
        .join(Report, Report.id == ExtractedTestResult.report_id)
        .where(
            Report.user_id == user_id,
            ExtractedTestResult.user_id == user_id,
            ExtractedTestResult.analyte_code.is_not(None),
            ExtractedTestResult.is_calculated.is_(False),
            subject_filter,
        )
    )
    if analyte:
        q = q.where(ExtractedTestResult.analyte_code == analyte)
    series: dict[tuple[str, str, str], dict[str, Any]] = {}
    excluded: dict[str, int] = {}
    for row, report_date, created_at, report_name in session.execute(q).all():
        code = row.analyte_code
        if row.verification_status not in ("verified", "user_confirmed"):
            excluded[code] = excluded.get(code, 0) + 1
            continue
        if row.value_normalized is None or row.unit_normalized is None or row.value_operator not in (None, "="):
            excluded[code] = excluded.get(code, 0) + 1
            continue
        key = (code, row.unit_normalized, row.specimen or "default")
        a = catalog.analytes.get(code)
        s = series.setdefault(
            key,
            {
                "analyte_code": code,
                "name": a.name(language) if a else code,
                "category": a.category if a else None,
                "unit": display_unit(row.unit_normalized),
                "specimen": row.specimen,
                "points": [],
            },
        )
        measured = row.measured_at or report_date or created_at.date()
        s["points"].append(
            {
                "date": measured.isoformat(),
                "date_source": "report" if (row.measured_at or report_date) else "upload",
                "value": float(row.value_normalized),
                "original_value": row.raw_value_text,
                "original_unit": row.unit_original,
                "ref_low": float(row.ref_low_normalized) if row.ref_low_normalized is not None else None,
                "ref_high": float(row.ref_high_normalized) if row.ref_high_normalized is not None else None,
                "comparison": row.interpretation,
                "report_id": str(row.report_id),
                "report_name": report_name,
            }
        )
    out = []
    for s in series.values():
        s["points"].sort(key=lambda p: p["date"])
        refs = {(p["ref_low"], p["ref_high"]) for p in s["points"]}
        s["reference_intervals_vary"] = len(refs) > 1
        out.append(s)
    out.sort(key=lambda s: (s["category"] or "", s["name"]))
    return {
        "series": out,
        "excluded_counts": excluded,
        "note": "Only verified values in the same unit are compared. Changes over time are shown for information and are not a clinical judgement of improvement or deterioration. Laboratories may use different methods and reference intervals.",
    }
