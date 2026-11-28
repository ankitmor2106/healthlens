"""Synthetic laboratory report generator (SYNTHETIC DATA — NOT REAL PATIENTS).

Produces realistic-looking Indian laboratory report PDFs and photo-like image variants,
together with ground-truth JSON, for demos, automated tests and evaluation benchmarks.
All names, identifiers and laboratories are fictitious and clearly labelled as synthetic.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pymupdf

PANELS: dict[str, list[tuple[str, str, str, str]]] = {
    # (printed test name, analyte code, unit, reference interval)
    "cbc": [
        ("Haemoglobin (Hb)", "hemoglobin", "g/dL", "13.0 - 17.0"),
        ("Total Leucocyte Count (TLC)", "wbc_count", "/cumm", "4000 - 11000"),
        ("Platelet Count", "platelet_count", "lakh/cumm", "1.5 - 4.5"),
        ("RBC Count", "rbc_count", "million/cumm", "4.5 - 5.5"),
        ("Packed Cell Volume (PCV)", "hematocrit", "%", "40 - 50"),
        ("MCV", "mcv", "fL", "83 - 101"),
        ("MCH", "mch", "pg", "27 - 32"),
        ("MCHC", "mchc", "g/dL", "31.5 - 34.5"),
        ("Neutrophils", "neutrophils_pct", "%", "40 - 80"),
        ("Lymphocytes", "lymphocytes_pct", "%", "20 - 40"),
    ],
    "lipid": [
        ("Total Cholesterol", "total_cholesterol", "mg/dL", "< 200"),
        ("Triglycerides", "triglycerides", "mg/dL", "< 150"),
        ("HDL Cholesterol", "hdl_cholesterol", "mg/dL", "> 40"),
        ("LDL Cholesterol", "ldl_cholesterol", "mg/dL", "< 100"),
    ],
    "glucose": [
        ("Fasting Blood Sugar (FBS)", "glucose_fasting", "mg/dL", "70 - 100"),
        ("HbA1c", "hba1c", "%", "4.0 - 5.6"),
    ],
    "lft": [
        ("Total Bilirubin", "bilirubin_total", "mg/dL", "0.3 - 1.2"),
        ("Direct Bilirubin", "bilirubin_direct", "mg/dL", "0.0 - 0.3"),
        ("SGPT (ALT)", "alt", "U/L", "0 - 41"),
        ("SGOT (AST)", "ast", "U/L", "0 - 40"),
        ("Alkaline Phosphatase", "alp", "U/L", "40 - 129"),
        ("Total Protein", "total_protein", "g/dL", "6.4 - 8.3"),
        ("Albumin", "albumin", "g/dL", "3.5 - 5.2"),
    ],
    "kft": [
        ("Serum Creatinine", "creatinine", "mg/dL", "0.7 - 1.3"),
        ("Blood Urea", "urea", "mg/dL", "17 - 43"),
        ("Uric Acid", "uric_acid", "mg/dL", "3.5 - 7.2"),
        ("Sodium (Na+)", "sodium", "mmol/L", "136 - 145"),
        ("Potassium (K+)", "potassium", "mmol/L", "3.5 - 5.1"),
        ("Chloride (Cl-)", "chloride", "mmol/L", "98 - 107"),
    ],
    "thyroid": [
        ("TSH (Ultrasensitive)", "tsh", "µIU/mL", "0.27 - 4.20"),
        ("Free T4", "free_t4", "ng/dL", "0.93 - 1.70"),
        ("Free T3", "free_t3", "pg/mL", "2.0 - 4.4"),
    ],
}

NORMAL_VALUES: dict[str, str] = {
    "hemoglobin": "14.2", "wbc_count": "7,200", "platelet_count": "2.6", "rbc_count": "4.9", "hematocrit": "44.1",
    "mcv": "89.5", "mch": "29.1", "mchc": "32.8", "neutrophils_pct": "58", "lymphocytes_pct": "32",
    "total_cholesterol": "176", "triglycerides": "120", "hdl_cholesterol": "48", "ldl_cholesterol": "92",
    "glucose_fasting": "88", "hba1c": "5.2",
    "bilirubin_total": "0.8", "bilirubin_direct": "0.2", "alt": "28", "ast": "25", "alp": "82",
    "total_protein": "7.1", "albumin": "4.4",
    "creatinine": "0.9", "urea": "28", "uric_acid": "5.4", "sodium": "140", "potassium": "4.3", "chloride": "102",
    "tsh": "2.10", "free_t4": "1.21", "free_t3": "3.1",
}

SYNTHETIC_NAMES = ["Demo Patient A", "Demo Patient B", "Sample Person C", "Test Subject D", "Synthetic User E"]


@dataclass
class SyntheticCase:
    case_id: str
    title: str
    panels: list[str]
    overrides: dict[str, str] = field(default_factory=dict)
    flags: dict[str, str] = field(default_factory=dict)
    age: int = 45
    sex: str = "M"
    days_old: int = 1
    expected_urgency: str = "lower_apparent_urgency"
    category: str = "within_range"
    variant: str = "pdf"  # pdf | photo | rotated | blurred | low_contrast | scanned_pdf
    extra_lines: list[str] = field(default_factory=list)
    drop_tests: list[str] = field(default_factory=list)
    symptoms: list[str] = field(default_factory=list)
    patient_context: dict[str, Any] = field(default_factory=dict)
    custom_rows: list[list[str]] = field(default_factory=list)  # [printed, code|"", unit, ref, value]
    unit_overrides: dict[str, list[str]] = field(default_factory=dict)  # code -> [unit, ref]
    demographics: bool = True
    expected_rejection: str | None = None  # upload validation error code, if the file must be rejected
    reviewed_by_professional: bool = False
    notes: str = ""


def _rows(case: SyntheticCase) -> list[dict[str, str]]:
    rows = []
    for panel in case.panels:
        for printed, code, unit, ref in PANELS[panel]:
            if code in case.drop_tests:
                continue
            value = case.overrides.get(code, NORMAL_VALUES[code])
            if code in case.unit_overrides:
                unit, ref = case.unit_overrides[code]
            rows.append({"panel": panel, "name": printed, "code": code, "value": value, "unit": unit, "ref": ref,
                         "flag": case.flags.get(code, "")})
    for printed, code, unit, ref, value in case.custom_rows:
        rows.append({"panel": "other", "name": printed, "code": code, "value": value, "unit": unit, "ref": ref, "flag": ""})
    return rows


def render_pdf(case: SyntheticCase, path: Path, report_date: date) -> list[dict[str, str]]:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)  # A4 points
    rows = _rows(case)
    y = 40
    page.insert_text((40, y), "SYNTHETIC DIAGNOSTICS LAB", fontsize=15, fontname="hebo")
    y += 16
    page.insert_text((40, y), "Synthetic demonstration report - not a real patient - for testing HealthLens AI", fontsize=8, fontname="helv", color=(0.6, 0, 0))
    y += 22
    name = SYNTHETIC_NAMES[hash(case.case_id) % len(SYNTHETIC_NAMES)]
    page.insert_text((40, y), f"Patient Name : {name}", fontsize=9, fontname="helv")
    if case.demographics:
        page.insert_text((330, y), f"Age/Sex : {case.age} Y / {case.sex}", fontsize=9, fontname="helv")
    y += 13
    page.insert_text((40, y), f"Patient ID : SYN-{abs(hash(case.case_id)) % 100000:05d}", fontsize=9, fontname="helv")
    page.insert_text((330, y), f"Collected On : {report_date.strftime('%d/%m/%Y')}", fontsize=9, fontname="helv")
    y += 13
    page.insert_text((40, y), "Ref. By : Dr. Synthetic Reference", fontsize=9, fontname="helv")
    page.insert_text((330, y), f"Reported On : {report_date.strftime('%d/%m/%Y')}", fontsize=9, fontname="helv")
    y += 12
    page.draw_line((40, y), (555, y), color=(0.3, 0.3, 0.3), width=0.6)
    y += 18
    cols = {"name": 40, "value": 270, "unit": 350, "ref": 440}
    titles = {"cbc": "COMPLETE BLOOD COUNT", "lipid": "LIPID PROFILE", "glucose": "DIABETES PANEL",
              "lft": "LIVER FUNCTION TEST", "kft": "KIDNEY FUNCTION TEST", "thyroid": "THYROID PROFILE",
              "other": "OTHER INVESTIGATIONS"}
    current_panel = None
    for row in rows:
        if row["panel"] != current_panel:
            current_panel = row["panel"]
            y += 6
            page.insert_text((40, y), titles[current_panel], fontsize=10, fontname="hebo")
            y += 15
            for key, title in (("name", "Test"), ("value", "Result"), ("unit", "Unit"), ("ref", "Bio. Ref. Interval")):
                page.insert_text((cols[key], y), title, fontsize=9, fontname="hebo")
            y += 4
            page.draw_line((40, y), (555, y), color=(0.6, 0.6, 0.6), width=0.4)
            y += 13
        page.insert_text((cols["name"], y), row["name"], fontsize=9, fontname="helv")
        value_text = row["value"] + (f" {row['flag']}" if row["flag"] else "")
        page.insert_text((cols["value"], y), value_text, fontsize=9, fontname="hebo" if row["flag"] else "helv")
        page.insert_text((cols["unit"], y), row["unit"], fontsize=9, fontname="helv")
        page.insert_text((cols["ref"], y), row["ref"], fontsize=9, fontname="helv")
        y += 15
        if y > 780:
            page = doc.new_page(width=595, height=842)
            y = 50
    for line in case.extra_lines:
        y += 14
        page.insert_text((40, y), line, fontsize=8, fontname="helv")
    y += 24
    page.insert_text((40, y), "*** End of Report ***", fontsize=8, fontname="helv")
    doc.save(path)
    doc.close()
    return rows


def degrade(png: np.ndarray, variant: str, rng: random.Random) -> np.ndarray:
    img = png.copy()
    if variant in ("photo", "rotated", "blurred", "low_contrast"):
        h, w = img.shape[:2]
        # Slight perspective + paper tone + noise to imitate a phone photo.
        d = 0.02
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        jitter = lambda: rng.uniform(-d, d)  # noqa: E731
        dst = np.float32([[w * jitter(), h * jitter()], [w * (1 + jitter()), h * jitter()],
                          [w * (1 + jitter()), h * (1 + jitter())], [w * jitter(), h * (1 + jitter())]])
        m = cv2.getPerspectiveTransform(src, dst)
        img = cv2.warpPerspective(img, m, (w, h), borderValue=(235, 232, 225))
        noise = np.random.default_rng(rng.randint(0, 10_000)).normal(0, 6, img.shape)
        img = np.clip(img.astype(np.float32) * 0.94 + 10 + noise, 0, 255).astype(np.uint8)
        small_angle = rng.uniform(-2.0, 2.0)
        mr = cv2.getRotationMatrix2D((w / 2, h / 2), small_angle, 1.0)
        img = cv2.warpAffine(img, mr, (w, h), borderValue=(235, 232, 225))
    if variant == "rotated":
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if variant == "blurred":
        img = cv2.GaussianBlur(img, (0, 0), 2.6)
    if variant == "low_contrast":
        img = np.clip(img.astype(np.float32) * 0.45 + 120, 0, 255).astype(np.uint8)
    return img


def build_case(case: SyntheticCase, out_dir: Path, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    report_date = today - timedelta(days=case.days_old)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{case.case_id}.pdf"
    rows = render_pdf(case, pdf_path, report_date)
    file_path = pdf_path
    if case.variant != "pdf":
        doc = pymupdf.open(pdf_path)
        pix = doc[0].get_pixmap(dpi=200)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
        doc.close()
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        rng = random.Random(case.case_id)
        if case.variant == "scanned_pdf":
            img = degrade(bgr, "photo", rng)
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            assert ok
            scan = pymupdf.open()
            p = scan.new_page(width=595, height=842)
            p.insert_image(p.rect, stream=buf.tobytes())
            file_path = out_dir / f"{case.case_id}.scanned.pdf"
            scan.save(file_path)
            scan.close()
        else:
            img = degrade(bgr, case.variant, rng)
            file_path = out_dir / f"{case.case_id}.{case.variant}.jpg"
            cv2.imwrite(str(file_path), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        pdf_path.unlink(missing_ok=True)
    expected = {
        "case": asdict(case),
        "file": file_path.name,
        "report_date": report_date.isoformat(),
        "expected_results": [{"code": r["code"], "value": r["value"].replace(",", ""), "unit": r["unit"], "ref": r["ref"]}
                             for r in rows if r["code"]],
        "synthetic": True,
    }
    return expected


def write_expected(expected: dict[str, Any], expected_dir: Path) -> None:
    expected_dir.mkdir(parents=True, exist_ok=True)
    (expected_dir / f"{expected['case']['case_id']}.json").write_text(json.dumps(expected, indent=2, ensure_ascii=False))
