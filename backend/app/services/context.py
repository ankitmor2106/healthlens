"""Patient context assembly and DB ↔ domain conversions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.tables import ExtractedTestResult, FamilyMember, Profile, Report
from app.schemas.domain import NormalizedResult, PatientContext


def _age(dob: date | None, on: date | None = None) -> int | None:
    if dob is None:
        return None
    on = on or date.today()
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def build_context(session: Session, report: Report) -> PatientContext:
    profile = session.get(Profile, report.user_id)
    family_member = (
        session.execute(
            select(FamilyMember).where(
                FamilyMember.id == report.family_member_id,
                FamilyMember.user_id == report.user_id,
            )
        ).scalar_one_or_none()
        if report.family_member_id
        else None
    )
    ctx_data: dict[str, Any] = report.context or {}
    demographics = ctx_data.get("report_demographics") or {}
    # The report's own printed demographics describe the person tested; otherwise use the
    # assigned family profile, or the account profile only for the account holder.
    subject_profile = family_member or (profile if ctx_data.get("subject_is_account_holder") is not False else None)
    age = demographics.get("age_years")
    if age is None and subject_profile is not None:
        age = _age(subject_profile.date_of_birth, report.report_date)
    sex = demographics.get("sex") or (
        subject_profile.sex if subject_profile and subject_profile.sex in ("male", "female") else None
    )
    pregnancy = ctx_data.get("pregnancy_status") or (
        subject_profile.pregnancy_status if subject_profile else "unknown"
    )
    report_age = (date.today() - report.report_date).days if report.report_date else None
    return PatientContext(
        age_years=age,
        sex=sex,
        pregnancy_status=pregnancy or "unknown",
        known_conditions=list(subject_profile.known_conditions or []) if subject_profile else [],
        symptoms=list(ctx_data.get("symptoms") or []),
        symptom_check_completed=bool(ctx_data.get("symptom_check_completed")),
        report_date=report.report_date,
        report_age_days=report_age,
        results_are_current=ctx_data.get("results_are_current"),
    )


def _f(d: Decimal | None) -> float | None:
    return float(d) if d is not None else None


def row_to_result(row: ExtractedTestResult, catalog_safety: dict[str, bool]) -> NormalizedResult:
    return NormalizedResult(
        id=str(row.id),
        analyte_code=row.analyte_code,
        normalized_name=row.normalized_name,
        loinc_code=row.loinc_code,
        category=row.category,
        original_name=row.original_name,
        raw_value_text=row.raw_value_text,
        value_numeric=_f(row.value_numeric),
        value_operator=row.value_operator,
        qualitative_value=row.qualitative_value,
        unit_original=row.unit_original,
        unit_normalized=row.unit_normalized,
        value_normalized=_f(row.value_normalized),
        reference_range_text=row.reference_range_text,
        ref_low=_f(row.ref_low),
        ref_high=_f(row.ref_high),
        ref_low_normalized=_f(row.ref_low_normalized),
        ref_high_normalized=_f(row.ref_high_normalized),
        lab_flag=row.lab_flag,
        interpretation=row.interpretation or "unknown",
        verification_status=row.verification_status,
        verification_notes=list(row.verification_notes or []),
        ocr_suspicions=list(row.ocr_suspicions or []),
        extraction_source=row.extraction_source,
        extraction_confidence=row.extraction_confidence,
        is_calculated=row.is_calculated,
        calculation=row.calculation,
        page_number=row.page_number,
        row_index=row.row_index,
        bbox=row.bbox,
        method=row.method,
        specimen=row.specimen,
        measured_at=row.measured_at,
        safety_relevant=catalog_safety.get(row.analyte_code or "", False),
    )


def result_to_row(r: NormalizedResult, report: Report) -> ExtractedTestResult:
    def d(x: float | None) -> Decimal | None:
        return Decimal(str(round(x, 6))) if x is not None else None

    return ExtractedTestResult(
        report_id=report.id,
        user_id=report.user_id,
        page_number=r.page_number,
        row_index=r.row_index,
        analyte_code=r.analyte_code,
        original_name=r.original_name[:200],
        normalized_name=r.normalized_name,
        loinc_code=r.loinc_code,
        category=r.category,
        raw_value_text=r.raw_value_text[:100],
        value_numeric=d(r.value_numeric),
        value_operator=r.value_operator,
        qualitative_value=r.qualitative_value,
        unit_original=r.unit_original,
        unit_normalized=r.unit_normalized,
        value_normalized=d(r.value_normalized),
        reference_range_text=r.reference_range_text,
        ref_low=d(r.ref_low),
        ref_high=d(r.ref_high),
        ref_low_normalized=d(r.ref_low_normalized),
        ref_high_normalized=d(r.ref_high_normalized),
        lab_flag=r.lab_flag,
        specimen=r.specimen,
        method=r.method,
        bbox=r.bbox,
        extraction_confidence=r.extraction_confidence,
        extraction_source=r.extraction_source,
        verification_status=r.verification_status,
        verification_notes=r.verification_notes,
        ocr_suspicions=r.ocr_suspicions,
        interpretation=r.interpretation,
        is_calculated=r.is_calculated,
        calculation=r.calculation,
        measured_at=r.measured_at,
    )


def load_results(session: Session, report_id: Any) -> list[NormalizedResult]:
    from app.clinical_engine.catalog import get_catalog

    safety = {c: a.safety_relevant for c, a in get_catalog().analytes.items()}
    rows = session.execute(
        select(ExtractedTestResult)
        .where(ExtractedTestResult.report_id == report_id)
        .order_by(ExtractedTestResult.is_calculated, ExtractedTestResult.page_number, ExtractedTestResult.row_index)
    ).scalars()
    return [row_to_result(r, safety) for r in rows]


def emergency_number() -> str:
    return get_settings().emergency_number
