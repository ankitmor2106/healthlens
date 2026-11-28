from decimal import Decimal

import pytest

from app.clinical_engine.catalog import get_catalog
from app.clinical_engine.units import canonical_unit
from app.clinical_engine.values import interpret, parse_reference_range, parse_value


@pytest.mark.parametrize(
    ("raw", "num", "op", "flag"),
    [
        ("13.5", Decimal("13.5"), None, None),
        ("1,50,000", Decimal("150000"), None, None),
        ("150,000", Decimal("150000"), None, None),
        ("4.5 x 10^3", Decimal("4500"), None, None),
        ("4.5×10³", Decimal("4500"), None, None),
        ("<0.01", Decimal("0.01"), "<", None),
        ("> 1000", Decimal("1000"), ">", None),
        ("13.5 H", Decimal("13.5"), None, "H"),
        ("H 13.5", Decimal("13.5"), None, "H"),
        ("10.9L", Decimal("10.9"), None, "L"),
        ("12.5 (L)", Decimal("12.5"), None, "L"),
        ("Less than 5", Decimal("5"), "<", None),
        ("-2.5", Decimal("-2.5"), None, None),
    ],
)
def test_parse_numeric_values(raw, num, op, flag):
    p = parse_value(raw)
    assert p.numeric == num
    assert p.operator == op
    assert p.flag == flag
    assert not p.unreadable


def test_qualitative_and_unreadable():
    assert parse_value("Negative").qualitative == "negative"
    assert parse_value("Not detected").qualitative == "not_detected"
    assert parse_value("--").unreadable


@pytest.mark.parametrize("raw", ["1O.5", "l3.5", "6.B"])
def test_ocr_confusion_is_flagged_not_fixed(raw):
    p = parse_value(raw)
    assert p.numeric is None and p.unreadable
    assert any(s["type"] == "ocr_character_confusion" for s in p.suspicions)


def test_comma_decimal_is_ambiguous():
    p = parse_value("13,5")
    assert any(s["type"] == "comma_decimal_ambiguous" for s in p.suspicions)


@pytest.mark.parametrize(
    ("raw", "kind", "low", "high"),
    [
        ("13.0 - 17.0", "interval", Decimal("13.0"), Decimal("17.0")),
        ("13 – 17 g/dL", "interval", Decimal("13"), Decimal("17")),
        ("< 200", "upper_only", None, Decimal("200")),
        ("Up to 40", "upper_only", None, Decimal("40")),
        ("> 40", "lower_only", Decimal("40"), None),
        ("10 to 20", "interval", Decimal("10"), Decimal("20")),
    ],
)
def test_reference_ranges(raw, kind, low, high):
    r = parse_reference_range(raw)
    assert r is not None and r.kind == kind and r.low == low and r.high == high


def test_sex_specific_and_multiple_category_ranges():
    r = parse_reference_range("Male: 13-17 Female: 12-15")
    assert r.kind == "sex_specific" and r.by_sex["female"].low == Decimal("12")
    m = parse_reference_range("Desirable: < 200 Borderline: 200-239 High: >= 240")
    assert m.kind == "multiple" and m.high == Decimal("200")


def test_interpretation_with_operators():
    rr = parse_reference_range("0.27 - 4.20")
    assert interpret(parse_value("<0.01"), rr) == "below_range"
    assert interpret(parse_value("5.1"), rr) == "above_range"
    assert interpret(parse_value("2.0"), rr) == "within_range"
    assert interpret(parse_value("2.0"), None) == "no_reference"
    assert interpret(parse_value("> 1000"), parse_reference_range("0 - 2000")) == "unknown"


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("Haemoglobin (Hb)", "hemoglobin"), ("SGPT (ALT)", "alt"), ("SGOT", "ast"), ("Fasting Blood Sugar (FBS)", "glucose_fasting"),
        ("Blood Sugar (Fasting)", "glucose_fasting"), ("Total Leucocyte Count", "wbc_count"), ("TLC", "wbc_count"),
        ("S. Creatinine", "creatinine"), ("TSH (Ultrasensitive)", "tsh"), ("HbA1c", "hba1c"), ("K+", "potassium"),
        ("LDL Cholesterol (Calculated)", "ldl_cholesterol"), ("Hemoglobin A1c (HPLC)", "hba1c"),
    ],
)
def test_alias_matching(name, code):
    m = get_catalog().match(name)
    assert m is not None and m.analyte.code == code


def test_unknown_and_ambiguous_names_are_not_guessed():
    c = get_catalog()
    assert c.match("Vitamin D") is None
    assert c.match("Patient Name") is None
    assert c.match("Glucose (2 hr after 75 g)") is None  # timing qualifier that cannot be placed


def test_validated_conversions_only():
    c = get_catalog()
    assert c.convert(c.get("platelet_count"), Decimal("1.5"), "lakh/cumm")[0] == Decimal("150.0")
    assert c.convert(c.get("glucose_fasting"), Decimal("5.5"), "mmol/L")[0] == Decimal("99.0880")
    assert c.convert(c.get("creatinine"), Decimal("88.4"), "µmol/L")[0].quantize(Decimal("0.01")) == Decimal("1.00")
    # No conversion between unrelated units / analytes.
    assert c.convert(c.get("hemoglobin"), Decimal("8.0"), "mmol/L") is None
    assert c.convert(c.get("tsh"), Decimal("2"), "mIU/mL") is None
    assert canonical_unit("mIU/mL") is None  # never merged with µIU/mL


def test_hba1c_ifcc_linear_conversion():
    c = get_catalog()
    value, unit = c.convert(c.get("hba1c"), Decimal("48"), "mmol/mol")
    assert unit == "%" and abs(float(value) - 6.54) < 0.01
