from datetime import date, timedelta

from app.clinical_engine.calculations import ckd_epi_2021, kdigo_category
from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.normalization import normalize_results
from app.clinical_engine.safety import assess
from app.schemas.domain import PatientContext, RawResult, Urgency


def raw(name, value, unit, ref, status="verified", row=0):
    return RawResult(original_name=name, raw_value_text=value, unit_text=unit, reference_text=ref, page_number=1, row_index=row,
                     line_text=f"{name} {value}", extraction_source="native_text", extraction_confidence=1.0,
                     verification_status=status)


def run(rows, ctx=None):
    ctx = ctx or PatientContext(age_years=45, sex="male", symptom_check_completed=True)
    out = normalize_results(rows, ctx, get_catalog())
    return out, assess(out.all_results, ctx, report_type=out.report_type)


def test_ckd_epi_2021_reference_values():
    # Hand-computed from the published equation: 142 × min(Scr/κ,1)^α × max(Scr/κ,1)^-1.200 × 0.9938^age × 1.012[F]
    # male 50 y, Scr 1.0: 142 × 1 × 1.1111^-1.2 (0.8812) × 0.7328 = 91.7
    # female 60 y, Scr 0.8: 142 × 1 × 1.1429^-1.2 (0.8519) × 0.6886 × 1.012 = 84.3
    assert round(ckd_epi_2021(1.0, 50, "male"), 1) == 91.7
    assert round(ckd_epi_2021(0.8, 60, "female"), 1) == 84.3
    assert kdigo_category(91) == "G1" and kdigo_category(14) == "G5" and kdigo_category(50) == "G3a"


def test_within_range_is_lower_urgency():
    _, s = run([raw("Hemoglobin", "14.2", "g/dL", "13.0-17.0"), raw("Platelet Count", "2.5", "lakh/cumm", "1.5-4.5", row=1)])
    assert s.urgency == Urgency.lower_apparent_urgency
    assert "does not guarantee" in s.recommended_action


def test_abnormal_non_critical_is_review():
    _, s = run([raw("Hemoglobin", "11.2", "g/dL", "13.0-17.0"), raw("SGPT", "88", "U/L", "0-40", row=1)])
    assert s.urgency == Urgency.non_emergency_review
    assert not s.offer_facility_search


def test_verified_critical_value_is_potential_emergency():
    _, s = run([raw("Potassium", "6.8", "mmol/L", "3.5-5.1"), raw("Sodium", "138", "mmol/L", "135-145", row=1)])
    assert s.urgency == Urgency.potential_emergency
    assert s.offer_facility_search and s.facility_search_type == "emergency"
    assert any("112" in x for x in s.emergency_instructions)


def test_reference_range_is_not_an_emergency_threshold():
    # Far outside the lab range but below the critical rule threshold.
    _, s = run([raw("Potassium", "5.9", "mmol/L", "3.5-5.1")])
    assert s.urgency == Urgency.non_emergency_review


def test_bound_operator_triggers_definitively():
    _, s = run([raw("Platelet Count", "<10", "10^3/uL", "150-450")])
    assert s.urgency == Urgency.potential_emergency


def test_unverified_possible_critical_is_unable_to_assess_not_lower():
    _out, s = run([raw("Potassium", "6.B", "mmol/L", "3.5-5.1"), raw("Sodium", "138", "mmol/L", "135-145", row=1)])
    assert s.urgency == Urgency.unable_to_assess
    assert s.unverified_safety_values


def test_implausible_value_dropped_decimal_requires_clarification():
    out, s = run([raw("Hemoglobin", "142", "g/dL", "13.0-17.0"), raw("Sodium", "138", "mmol/L", "135-145", row=1)])
    hb = next(r for r in out.results if r.analyte_code == "hemoglobin")
    assert hb.verification_status == "conflict"
    assert s.urgency == Urgency.unable_to_assess


def test_unsupported_report_is_unable_to_assess():
    out, s = run([raw("Vitamin D", "22", "ng/mL", "30-100")])
    assert out.report_type == "unsupported" and s.urgency == Urgency.unable_to_assess


def test_missing_reference_intervals_is_unable_to_assess():
    _, s = run([raw("Hemoglobin", "14.2", "g/dL", None)])
    assert s.urgency == Urgency.unable_to_assess


def test_emergency_symptom_with_normal_report():
    ctx = PatientContext(age_years=45, sex="male", symptoms=["chest_pain"], symptom_check_completed=True)
    _, s = run([raw("Hemoglobin", "14.2", "g/dL", "13.0-17.0")], ctx)
    assert s.urgency == Urgency.potential_emergency


def test_old_report_critical_value_downgraded_to_urgent():
    ctx = PatientContext(age_years=45, sex="male", report_date=date.today() - timedelta(days=200), report_age_days=200)
    _, s = run([raw("Potassium", "6.8", "mmol/L", "3.5-5.1")], ctx)
    assert s.urgency == Urgency.urgent_review
    assert any("200 days old" in x for x in s.limitations)


def test_pediatric_report_unable_to_assess():
    ctx = PatientContext(age_years=9, sex="female")
    _, s = run([raw("Hemoglobin", "11.0", "g/dL", "11.5-15.5")], ctx)
    assert s.urgency == Urgency.unable_to_assess


def test_pregnancy_context_requires_review():
    ctx = PatientContext(age_years=30, sex="female", pregnancy_status="pregnant")
    _, s = run([raw("TSH", "2.1", "µIU/mL", "0.27-4.20")], ctx)
    assert s.urgency == Urgency.non_emergency_review
    assert any(r.rule_id == "ctx.pregnancy.review" for r in s.reasons)


def test_symptoms_not_assessed_is_disclosed():
    ctx = PatientContext(age_years=45, sex="male")
    _, s = run([raw("Hemoglobin", "14.2", "g/dL", "13.0-17.0")], ctx)
    assert s.symptom_check_recommended
    assert any("symptoms" in x.lower() for x in s.limitations)


def test_calculations_only_when_inputs_verified_and_context_present():
    rows = [raw("S. Creatinine", "1.0", "mg/dL", "0.7-1.3"), raw("Total Cholesterol", "200", "mg/dL", "<200", row=1),
            raw("HDL", "50", "mg/dL", ">40", row=2), raw("Triglycerides", "150", "mg/dL", "<150", row=3)]
    out = normalize_results(rows, PatientContext(age_years=50, sex="male"), get_catalog())
    calc = {r.analyte_code: r for r in out.calculated}
    assert calc["egfr"].value_normalized == 91.7
    assert calc["ldl_cholesterol"].value_normalized == 120.0
    assert calc["non_hdl_cholesterol"].value_normalized == 150.0
    assert calc["egfr"].interpretation == "no_reference"  # never an invented reference interval
    out2 = normalize_results(rows, PatientContext(), get_catalog())
    assert "egfr" not in {r.analyte_code for r in out2.calculated}
    assert any("age and sex" in n for n in out2.notes)


def test_friedewald_not_used_for_high_triglycerides():
    rows = [raw("Total Cholesterol", "260", "mg/dL", "<200"), raw("HDL", "40", "mg/dL", ">40", row=1),
            raw("Triglycerides", "450", "mg/dL", "<150", row=2)]
    out = normalize_results(rows, PatientContext(), get_catalog())
    assert "ldl_cholesterol" not in {r.analyte_code for r in out.calculated}


def test_contradictory_values_marked_conflict():
    rows = [raw("Total Bilirubin", "0.8", "mg/dL", "0.3-1.2"), raw("Direct Bilirubin", "1.5", "mg/dL", "0-0.3", row=1)]
    out = normalize_results(rows, PatientContext(), get_catalog())
    assert out.inconsistencies and all(r.verification_status == "conflict" for r in out.results)


def test_lab_flag_mismatch_detected():
    out = normalize_results([raw("Hemoglobin", "14.2 L", "g/dL", "13.0-17.0")], PatientContext(), get_catalog())
    assert any(s["type"] == "lab_flag_mismatch" for s in out.results[0].ocr_suspicions)


def test_neutrophil_absolute_count_detected_by_unit():
    out = normalize_results([raw("Neutrophils", "0.4", "10^3/uL", "2.0-7.0")], PatientContext(age_years=40), get_catalog())
    assert out.results[0].analyte_code == "neutrophils_abs"


def test_unreadable_unit_on_safety_value_is_flagged():
    out = normalize_results([raw("Potassium", "6.8", "7P/6", "3.5-5.1")], PatientContext(), get_catalog())
    assert out.results[0].verification_status == "conflict"


def test_hindi_safety_messages():
    ctx = PatientContext(age_years=45, sex="male", symptom_check_completed=True)
    out = normalize_results([raw("Potassium", "6.8", "mmol/L", "3.5-5.1")], ctx, get_catalog())
    s = assess(out.all_results, ctx, report_type=out.report_type, language="hi")
    assert "112" in s.recommended_action and "आपात" in s.headline


def test_contradictory_non_safety_values_prevent_lower_urgency():
    rows = [raw("Total Cholesterol", "150", "mg/dL", "<200"), raw("HDL", "180", "mg/dL", ">40", row=1),
            raw("Hemoglobin", "14.2", "g/dL", "13-17", row=2)]
    _, s = run(rows)
    assert s.urgency == Urgency.unable_to_assess
