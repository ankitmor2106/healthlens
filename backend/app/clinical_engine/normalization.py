"""Clinical data normalisation: terminology, units, reference intervals, interpretation,
consistency checks and report-type classification. Entirely deterministic."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.clinical_engine.calculations import derive_calculations
from app.clinical_engine.catalog import Catalog
from app.clinical_engine.units import canonical_unit
from app.clinical_engine.values import (
    ParsedValue,
    ReferenceRange,
    interpret,
    parse_reference_range,
    parse_value,
    resolve_for_patient,
)
from app.schemas.domain import Inconsistency, NormalizedResult, PatientContext, RawResult

_COUNT_UNITS = {"/uL", "10^3/uL", "10^9/L", "lakh/uL"}
_FLAG_MAP = {
    "H": "H",
    "HH": "HH",
    "L": "L",
    "LL": "LL",
    "HIGH": "H",
    "LOW": "L",
    "CRITICAL": "CRITICAL",
    "A": "A",
    "ABNORMAL": "A",
    "*": "*",
}
_SUSPECT_TYPES = {
    "ocr_character_confusion",
    "comma_decimal_ambiguous",
    "multiple_decimal_points",
    "implausible_value",
    "lab_flag_mismatch",
    "irregular_separator",
    "unit_value_mismatch",
    "unit_unreadable",
    "unit_not_supported",
    "dual_ocr_disagreement",
}


@dataclass(slots=True)
class NormalizationOutput:
    results: list[NormalizedResult]
    calculated: list[NormalizedResult]
    inconsistencies: list[Inconsistency]
    report_type: str
    categories: list[str]
    unrecognized_count: int
    notes: list[str] = field(default_factory=list)

    @property
    def all_results(self) -> list[NormalizedResult]:
        return [*self.results, *self.calculated]


def _f(d: Decimal | None) -> float | None:
    return float(d) if d is not None else None


def _convert_bound(catalog: Catalog, analyte, bound: Decimal | None, unit: str | None) -> float | None:  # type: ignore[no-untyped-def]
    if bound is None:
        return None
    conv = catalog.convert(analyte, bound, unit)
    return _f(conv[0]) if conv else None


def normalize_one(raw: RawResult, context: PatientContext, catalog: Catalog) -> NormalizedResult:
    match = catalog.match(raw.original_name)
    pv: ParsedValue = parse_value(raw.raw_value_text)
    rr_full: ReferenceRange | None = parse_reference_range(raw.reference_text)
    rr = resolve_for_patient(rr_full, context.sex)
    unit_text = raw.unit_text or (rr_full.unit_hint if rr_full and rr_full.unit_hint else None)
    suspicions = list(raw.ocr_suspicions) + list(pv.suspicions)
    notes = list(raw.verification_notes)

    result = NormalizedResult(
        original_name=raw.original_name.strip()[:200],
        raw_value_text=raw.raw_value_text.strip()[:100],
        value_numeric=_f(pv.numeric),
        value_operator=pv.operator,
        qualitative_value=pv.qualitative,
        unit_original=unit_text,
        reference_range_text=raw.reference_text,
        reference_kind=rr_full.kind if rr_full else None,
        ref_low=_f(rr.low) if rr else None,
        ref_high=_f(rr.high) if rr else None,
        lab_flag=_FLAG_MAP.get((raw.flag_text or pv.flag or "").upper().strip("()* ") or "") if (raw.flag_text or pv.flag) else None,
        verification_status=raw.verification_status,
        extraction_source=raw.extraction_source,
        extraction_confidence=raw.extraction_confidence,
        page_number=raw.page_number,
        row_index=raw.row_index,
        bbox=raw.bbox.model_dump() if raw.bbox else None,
        method=raw.method,
        specimen=raw.specimen,
        measured_at=context.report_date,
    )
    if rr_full is not None and rr_full.kind == "sex_specific" and rr is None:
        notes.append({"type": "sex_specific_range", "detail": "reference interval depends on sex, which is not known"})

    if match is not None:
        analyte = match.analyte
        unit_token = canonical_unit(unit_text)
        # A differential reported as an absolute count is a different measurement.
        if analyte.code == "neutrophils_pct" and unit_token in _COUNT_UNITS:
            analyte = catalog.analytes["neutrophils_abs"]
        result.analyte_code = analyte.code
        result.normalized_name = analyte.name("en")
        result.loinc_code = analyte.loinc
        result.category = analyte.category
        result.safety_relevant = analyte.safety_relevant
        if match.method == "fuzzy":
            notes.append({"type": "fuzzy_name_match", "detail": f"name matched with similarity {match.score:.0f}/100"})
        if pv.numeric is not None:
            conv = catalog.convert(analyte, pv.numeric, unit_text)
            if conv is None and not unit_text:
                # No unit printed: assume canonical only if the value is plausible in it.
                if not catalog.implausible(analyte, pv.numeric):
                    result.unit_normalized = analyte.canonical_unit
                    result.value_normalized = float(pv.numeric)
                    notes.append(
                        {"type": "unit_missing", "detail": f"no unit printed; {analyte.canonical_unit} assumed for comparison only"}
                    )
                else:
                    suspicions.append(
                        {"type": "unit_value_mismatch", "detail": "no unit printed and value is implausible in the expected unit"}
                    )
            elif conv is None:
                if canonical_unit(unit_text) is None:
                    suspicions.append({"type": "unit_unreadable", "detail": f"unit '{unit_text}' was not recognised (possibly misread)"})
                elif analyte.safety_relevant:
                    suspicions.append(
                        {"type": "unit_not_supported", "detail": f"unit '{unit_text}' has no validated conversion for this test"}
                    )
                else:
                    notes.append(
                        {"type": "unit_not_convertible", "detail": f"unit '{unit_text}' has no validated conversion for this test"}
                    )
            else:
                value_c, unit_c = conv
                result.value_normalized = float(value_c)
                result.unit_normalized = unit_c
                if catalog.implausible(analyte, value_c):
                    suspicions.append(
                        {
                            "type": "implausible_value",
                            "detail": "value is outside the physiologically plausible range; possible extraction error (e.g. a missing decimal point) or unit error",
                        }
                    )
            # Row-association sanity check: a value orders of magnitude away from its own
            # row's reference interval suggests a misaligned row or a dropped decimal point.
            # Only applied to readings that were not independently verified (genuine extreme
            # values exist, e.g. ALT in the thousands).
            if rr is not None and pv.operator in (None, "=") and raw.verification_status not in ("verified", "user_confirmed"):
                if (rr.high is not None and rr.high > 0 and pv.numeric > rr.high * 10) or (
                    rr.low is not None and rr.low > 0 and pv.numeric < rr.low / 10
                ):
                    suspicions.append({"type": "implausible_value", "detail": "value is more than 10x away from its reference interval"})
            if rr is not None:
                result.ref_low_normalized = _convert_bound(catalog, analyte, rr.low, unit_text or result.unit_normalized)
                result.ref_high_normalized = _convert_bound(catalog, analyte, rr.high, unit_text or result.unit_normalized)

    result.interpretation = interpret(pv, rr) if not pv.unreadable else "unknown"
    # Cross-check the printed laboratory flag against our arithmetic comparison.
    if (result.lab_flag in ("H", "HH") and result.interpretation == "below_range") or (
        result.lab_flag in ("L", "LL") and result.interpretation == "above_range"
    ):
        suspicions.append({"type": "lab_flag_mismatch", "detail": "laboratory flag contradicts the value/reference comparison"})
    if result.lab_flag in ("H", "HH", "L", "LL") and result.interpretation == "within_range":
        suspicions.append(
            {"type": "lab_flag_mismatch", "detail": "laboratory flag indicates an abnormal value but the value is within the printed range"}
        )

    if pv.unreadable:
        result.verification_status = "conflict" if suspicions else "unverified"
        notes.append({"type": "unreadable_value", "detail": "the value could not be read reliably"})
    if any(s.get("type") in _SUSPECT_TYPES for s in suspicions) and result.verification_status != "user_confirmed":
        result.verification_status = "conflict"
    result.ocr_suspicions = suspicions
    result.verification_notes = notes
    return result


def _find(results: list[NormalizedResult], code: str) -> NormalizedResult | None:
    return next((r for r in results if r.analyte_code == code and r.value_normalized is not None), None)


def check_consistency(results: list[NormalizedResult]) -> list[Inconsistency]:
    issues: list[Inconsistency] = []

    def pair(a: str, b: str, cond, msg: str, severity: str = "extraction_suspect") -> None:  # type: ignore[no-untyped-def]
        ra, rb = _find(results, a), _find(results, b)
        if ra and rb and cond(ra.value_normalized, rb.value_normalized):
            issues.append(Inconsistency(type=f"{a}_vs_{b}", analytes=[a, b], severity=severity, message=msg))

    pair(
        "bilirubin_direct",
        "bilirubin_total",
        lambda d, t: d > t + 0.05,
        "Direct bilirubin is higher than total bilirubin, which is not physiologically possible; a value may have been misread.",
    )
    pair(
        "hdl_cholesterol",
        "total_cholesterol",
        lambda h, t: h > t,
        "HDL cholesterol is higher than total cholesterol; a value may have been misread.",
    )
    pair(
        "ldl_cholesterol",
        "total_cholesterol",
        lambda ldl, t: ldl > t,
        "LDL cholesterol is higher than total cholesterol; a value may have been misread.",
    )
    pair("albumin", "total_protein", lambda a, t: a > t, "Albumin is higher than total protein; a value may have been misread.")
    pair(
        "hba1c",
        "estimated_average_glucose",
        lambda a1c, eag: abs((28.7 * a1c - 46.7) - eag) > 0.15 * eag,
        "The reported estimated average glucose does not match the HbA1c value.",
        "informational",
    )
    diffs = [_find(results, c) for c in ("neutrophils_pct", "lymphocytes_pct", "monocytes_pct", "eosinophils_pct", "basophils_pct")]
    present = [d for d in diffs if d is not None]
    if len(present) >= 4:
        total = sum(d.value_normalized or 0 for d in present)
        if not 90 <= total <= 110:
            issues.append(
                Inconsistency(
                    type="differential_sum",
                    analytes=[d.analyte_code or "" for d in present],
                    severity="informational",
                    message=f"The white cell differential percentages add up to {total:.0f}% instead of about 100%.",
                )
            )
    return issues


def classify_report(results: list[NormalizedResult]) -> tuple[str, list[str]]:
    cats = sorted({r.category for r in results if r.category})
    if not results:
        return "unknown", []
    if not cats:
        return "unsupported", []
    return (cats[0] if len(cats) == 1 else "mixed"), cats


def normalize_results(raw_results: list[RawResult], context: PatientContext, catalog: Catalog) -> NormalizationOutput:
    results = [normalize_one(r, context, catalog) for r in raw_results]
    # Duplicate analytes on one report (e.g. repeated in a summary table): keep the first
    # verified occurrence for calculations; all rows are still stored.
    inconsistencies = check_consistency(results)
    for issue in inconsistencies:
        if issue.severity == "extraction_suspect":
            for r in results:
                if r.analyte_code in issue.analytes and r.verification_status != "user_confirmed":
                    r.verification_status = "conflict"
                    r.ocr_suspicions.append({"type": "consistency_check", "detail": issue.message})
    calculated, notes = derive_calculations(results, context, catalog)
    report_type, cats = classify_report(results)
    unrecognized = sum(1 for r in results if r.analyte_code is None)
    return NormalizationOutput(
        results=results,
        calculated=calculated,
        inconsistencies=inconsistencies,
        report_type=report_type,
        categories=cats,
        unrecognized_count=unrecognized,
        notes=notes,
    )
