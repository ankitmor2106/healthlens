"""Deterministic, published clinical calculations.

Each calculation is only performed when (a) the result is not already reported by the
laboratory, (b) every input is verified (or user-confirmed) and in the canonical unit, and
(c) all required patient context is available. Calculated values carry the formula and
source, and never receive an invented reference interval.
"""

from __future__ import annotations

from collections.abc import Callable

from app.clinical_engine.catalog import Catalog
from app.schemas.domain import NormalizedResult, PatientContext

FORMULAS = {
    "egfr_ckd_epi_2021": {
        "name": "CKD-EPI 2021 creatinine equation (race-free)",
        "source": "Inker LA, et al. N Engl J Med 2021;385:1737-1749",
    },
    "ldl_friedewald": {
        "name": "Friedewald equation (LDL = TC − HDL − TG/5, mg/dL; only when TG < 400 mg/dL)",
        "source": "Friedewald WT, Levy RI, Fredrickson DS. Clin Chem 1972;18:499-502",
    },
    "non_hdl": {"name": "Non-HDL cholesterol = Total cholesterol − HDL cholesterol", "source": "Arithmetic definition"},
    "eag_adag": {
        "name": "Estimated average glucose (mg/dL) = 28.7 × HbA1c(%) − 46.7",
        "source": "Nathan DM, et al. Diabetes Care 2008;31:1473-1478 (ADAG study)",
    },
    "globulin": {"name": "Globulin = Total protein − Albumin", "source": "Arithmetic definition"},
    "ag_ratio": {"name": "Albumin/Globulin ratio = Albumin ÷ Globulin", "source": "Arithmetic definition"},
    "indirect_bilirubin": {"name": "Indirect bilirubin = Total − Direct bilirubin", "source": "Arithmetic definition"},
}

KDIGO_GFR_CATEGORIES = [
    (90, "G1"),
    (60, "G2"),
    (45, "G3a"),
    (30, "G3b"),
    (15, "G4"),
    (0, "G5"),
]


def ckd_epi_2021(creatinine_mg_dl: float, age: int, sex: str) -> float:
    if sex == "female":
        kappa, alpha, sex_factor = 0.7, -0.241, 1.012
    else:
        kappa, alpha, sex_factor = 0.9, -0.302, 1.0
    ratio = creatinine_mg_dl / kappa
    return 142 * (min(ratio, 1) ** alpha) * (max(ratio, 1) ** -1.200) * (0.9938**age) * sex_factor


def kdigo_category(egfr: float) -> str:
    for threshold, label in KDIGO_GFR_CATEGORIES:
        if egfr >= threshold:
            return label
    return "G5"


def _usable(r: NormalizedResult | None) -> bool:
    return r is not None and r.is_trusted and r.value_normalized is not None and r.value_operator in (None, "=")


def _make(
    catalog: Catalog, code: str, value: float, formula: str, inputs: dict[str, float], extra: dict | None = None, measured_at=None
) -> NormalizedResult:
    analyte = catalog.analytes[code]
    rounded = round(value, 2 if value < 10 else 1)
    calc = {"formula_id": formula, **FORMULAS[formula], "inputs": inputs}
    if extra:
        calc.update(extra)
    return NormalizedResult(
        analyte_code=code,
        normalized_name=analyte.name("en"),
        loinc_code=analyte.loinc,
        category=analyte.category,
        original_name=f"{analyte.name('en')} (calculated)",
        raw_value_text=str(rounded),
        value_numeric=rounded,
        unit_original=analyte.canonical_unit,
        unit_normalized=analyte.canonical_unit,
        value_normalized=rounded,
        interpretation="no_reference",
        verification_status="verified",
        extraction_source="calculated",
        extraction_confidence=1.0,
        is_calculated=True,
        calculation=calc,
        measured_at=measured_at,
        safety_relevant=analyte.safety_relevant,
    )


def derive_calculations(
    results: list[NormalizedResult], context: PatientContext, catalog: Catalog
) -> tuple[list[NormalizedResult], list[str]]:
    """Return (calculated results, notes about calculations that could not be performed)."""
    by_code: dict[str, NormalizedResult] = {}
    for r in results:
        if r.analyte_code and r.analyte_code not in by_code:
            by_code[r.analyte_code] = r
    out: list[NormalizedResult] = []
    notes: list[str] = []
    measured = next((r.measured_at for r in results if r.measured_at), None)

    def have(code: str) -> bool:
        return code in by_code

    def val(code: str) -> float:
        v = by_code[code].value_normalized
        assert v is not None
        return v

    rules: list[tuple[str, list[str], Callable[[], None]]] = []

    def egfr() -> None:
        if context.age_years is None or context.sex not in ("male", "female"):
            notes.append("eGFR was not calculated because age and sex (male/female) are needed for the CKD-EPI 2021 equation.")
            return
        if context.age_years < 18:
            notes.append("eGFR was not calculated: the CKD-EPI equation applies to adults.")
            return
        value = ckd_epi_2021(val("creatinine"), context.age_years, context.sex)
        out.append(
            _make(
                catalog,
                "egfr",
                value,
                "egfr_ckd_epi_2021",
                {"creatinine_mg_dl": val("creatinine"), "age_years": context.age_years},
                {
                    "sex_used": context.sex,
                    "kdigo_category": kdigo_category(value),
                    "kdigo_source": "KDIGO CKD guideline GFR categories (G1–G5)",
                },
                measured,
            )
        )

    def ldl() -> None:
        if val("triglycerides") >= 400:
            notes.append("LDL was not calculated because the Friedewald equation is not valid when triglycerides are 400 mg/dL or higher.")
            return
        value = val("total_cholesterol") - val("hdl_cholesterol") - val("triglycerides") / 5
        if value <= 0:
            return
        out.append(
            _make(
                catalog,
                "ldl_cholesterol",
                value,
                "ldl_friedewald",
                {"total_cholesterol": val("total_cholesterol"), "hdl": val("hdl_cholesterol"), "triglycerides": val("triglycerides")},
                measured_at=measured,
            )
        )

    def non_hdl() -> None:
        value = val("total_cholesterol") - val("hdl_cholesterol")
        if value > 0:
            out.append(
                _make(
                    catalog,
                    "non_hdl_cholesterol",
                    value,
                    "non_hdl",
                    {"total_cholesterol": val("total_cholesterol"), "hdl": val("hdl_cholesterol")},
                    measured_at=measured,
                )
            )

    def eag() -> None:
        value = 28.7 * val("hba1c") - 46.7
        out.append(_make(catalog, "estimated_average_glucose", value, "eag_adag", {"hba1c_percent": val("hba1c")}, measured_at=measured))

    def globulin() -> None:
        value = val("total_protein") - val("albumin")
        if value > 0:
            out.append(
                _make(
                    catalog,
                    "globulin",
                    value,
                    "globulin",
                    {"total_protein": val("total_protein"), "albumin": val("albumin")},
                    measured_at=measured,
                )
            )

    def indirect() -> None:
        value = val("bilirubin_total") - val("bilirubin_direct")
        if value >= 0:
            out.append(
                _make(
                    catalog,
                    "bilirubin_indirect",
                    value,
                    "indirect_bilirubin",
                    {"total": val("bilirubin_total"), "direct": val("bilirubin_direct")},
                    measured_at=measured,
                )
            )

    rules = [
        ("egfr", ["creatinine"], egfr),
        ("ldl_cholesterol", ["total_cholesterol", "hdl_cholesterol", "triglycerides"], ldl),
        ("non_hdl_cholesterol", ["total_cholesterol", "hdl_cholesterol"], non_hdl),
        ("estimated_average_glucose", ["hba1c"], eag),
        ("globulin", ["total_protein", "albumin"], globulin),
        ("bilirubin_indirect", ["bilirubin_total", "bilirubin_direct"], indirect),
    ]
    for target, inputs, fn in rules:
        if have(target):
            continue
        if not all(have(i) for i in inputs):
            continue
        if not all(_usable(by_code[i]) for i in inputs):
            notes.append(f"{catalog.analytes[target].name('en')} was not calculated because an input value is not verified.")
            continue
        fn()

    # A/G ratio depends on globulin, which may itself be calculated above.
    if not have("ag_ratio") and have("albumin"):
        glob = by_code.get("globulin") or next((c for c in out if c.analyte_code == "globulin"), None)
        if glob is not None and _usable(by_code["albumin"]) and _usable(glob) and glob.value_normalized:
            ratio = val("albumin") / glob.value_normalized
            out.append(
                _make(
                    catalog,
                    "ag_ratio",
                    ratio,
                    "ag_ratio",
                    {"albumin": val("albumin"), "globulin": glob.value_normalized},
                    measured_at=measured,
                )
            )
    return out, notes
