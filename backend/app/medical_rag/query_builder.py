"""Targeted retrieval queries generated from VERIFIED findings only.

Queries contain only analyte terminology (never names, identifiers or raw report text), so
they are safe to cache and could be sent to an external search service without personal data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.clinical_engine.catalog import Catalog
from app.medical_rag.retrieval import RetrievalQuery
from app.schemas.domain import NormalizedResult


@dataclass(frozen=True, slots=True)
class Pattern:
    id: str
    requires: tuple[tuple[str, str], ...]  # (analyte, direction) all required
    any_of: tuple[tuple[str, str], ...]  # at least one required (if non-empty)
    text: str
    terms: tuple[str, ...]
    tests: tuple[str, ...]


PATTERNS: tuple[Pattern, ...] = (
    Pattern(
        "microcytic_low_hb",
        (("hemoglobin", "low"), ("mcv", "low")),
        (),
        "anemia with low hemoglobin and small red blood cells (low MCV), such as iron deficiency",
        ("anemia", "iron deficiency", "low hemoglobin", "red blood cell indices"),
        ("hemoglobin", "mcv"),
    ),
    Pattern(
        "low_hb",
        (),
        (("hemoglobin", "low"), ("hematocrit", "low"), ("rbc_count", "low")),
        "low hemoglobin or hematocrit and anemia: causes and symptoms",
        ("anemia", "low hemoglobin", "hematocrit"),
        ("hemoglobin", "hematocrit", "rbc_count"),
    ),
    Pattern(
        "glycemia_high",
        (),
        (("glucose_fasting", "high"), ("hba1c", "high"), ("glucose_random", "high"), ("glucose_postprandial", "high")),
        "high blood glucose or HbA1c results and what they mean for diabetes or prediabetes",
        ("diabetes", "prediabetes", "blood glucose", "A1C"),
        ("glucose_fasting", "hba1c"),
    ),
    Pattern(
        "glucose_low",
        (),
        (("glucose_fasting", "low"), ("glucose_random", "low")),
        "low blood sugar (hypoglycemia) symptoms and causes",
        ("hypoglycemia", "low blood sugar"),
        ("glucose_fasting", "glucose_random"),
    ),
    Pattern(
        "lipids_high",
        (),
        (("total_cholesterol", "high"), ("ldl_cholesterol", "high"), ("triglycerides", "high"), ("non_hdl_cholesterol", "high")),
        "high cholesterol or triglycerides and heart disease risk",
        ("cholesterol", "LDL", "triglycerides", "heart disease"),
        ("total_cholesterol", "ldl_cholesterol", "triglycerides"),
    ),
    Pattern(
        "hdl_low", (("hdl_cholesterol", "low"),), (), "low HDL good cholesterol meaning", ("HDL", "good cholesterol"), ("hdl_cholesterol",)
    ),
    Pattern(
        "liver_enzymes_high",
        (),
        (("alt", "high"), ("ast", "high"), ("alp", "high"), ("ggt", "high")),
        "high liver enzymes ALT AST in liver function tests: possible causes",
        ("liver function tests", "ALT", "AST", "liver damage"),
        ("alt", "ast", "alp"),
    ),
    Pattern(
        "bilirubin_high",
        (),
        (("bilirubin_total", "high"), ("bilirubin_direct", "high")),
        "high bilirubin and jaundice",
        ("bilirubin", "jaundice"),
        ("bilirubin_total", "bilirubin_direct"),
    ),
    Pattern(
        "kidney_reduced",
        (),
        (("creatinine", "high"), ("urea", "high"), ("bun", "high"), ("egfr", "low")),
        "high creatinine or urea and reduced kidney function (GFR)",
        ("creatinine", "kidney disease", "GFR", "BUN"),
        ("creatinine", "urea", "egfr"),
    ),
    Pattern(
        "tsh_high",
        (("tsh", "high"),),
        (),
        "high TSH and an underactive thyroid (hypothyroidism)",
        ("TSH", "hypothyroidism", "thyroid"),
        ("tsh", "free_t4"),
    ),
    Pattern(
        "tsh_low",
        (("tsh", "low"),),
        (),
        "low TSH and an overactive thyroid (hyperthyroidism)",
        ("TSH", "hyperthyroidism", "thyroid"),
        ("tsh", "free_t4", "free_t3"),
    ),
    Pattern("uric_high", (("uric_acid", "high"),), (), "high uric acid levels and gout", ("uric acid", "gout"), ("uric_acid",)),
    Pattern(
        "potassium_abn",
        (),
        (("potassium", "high"), ("potassium", "low")),
        "abnormal potassium blood level meaning",
        ("potassium",),
        ("potassium",),
    ),
    Pattern(
        "sodium_abn",
        (),
        (("sodium", "high"), ("sodium", "low")),
        "abnormal sodium blood level meaning",
        ("sodium", "electrolyte"),
        ("sodium",),
    ),
    Pattern(
        "platelets_abn",
        (),
        (("platelet_count", "low"), ("platelet_count", "high")),
        "abnormal platelet count meaning and bleeding risk",
        ("platelet", "platelet count"),
        ("platelet_count",),
    ),
    Pattern(
        "wbc_abn",
        (),
        (("wbc_count", "high"), ("wbc_count", "low")),
        "high or low white blood cell count meaning",
        ("white blood cell", "WBC"),
        ("wbc_count",),
    ),
)

_DOCUMENT_QUERY_STOP = {
    "about", "after", "again", "also", "among", "been", "being", "below", "between", "during", "found",
    "from", "have", "into", "more", "other", "over", "patient", "report", "reported", "shows", "some",
    "that", "their", "there", "these", "this", "those", "through", "under", "used", "with", "within",
}
_PRIVATE_FIELD = re.compile(
    r"^\s*(?:patient\s+name|name|mrn|medical\s+record(?:\s+number)?|report\s+id|"
    r"reported\s+by|supervisor|attending|address|phone|mobile|email|date\s+of\s+(?:birth|incident|report)|"
    r"incident\s+date|report\s+date|time|location|ward|room|shift|age|sex|gender|dob)\b",
    re.I,
)


def build_document_queries(page_texts: list[str], max_queries: int = 3) -> list[RetrievalQuery]:
    """Build local, topic-level RAG queries when a document has no recognised lab findings.

    The query is embedded by the local retriever; identifiers, dates and numeric values are
    dropped before it reaches the knowledge search. It is never sent to the text-generation
    provider or persisted in the job output.
    """
    lines: list[str] = []
    for page in page_texts:
        for raw_line in page.splitlines():
            line = raw_line.strip()
            if not line or _PRIVATE_FIELD.search(line):
                continue
            line = re.sub(r"\b(?:MRN|UHID|Aadhaar|ABHA|patient\s+ID)\b\s*[:#-]?\s*[A-Z0-9/-]+", " ", line, flags=re.I)
            line = re.sub(r"\b\d+(?:[.,:/-]\d+)*\b", " ", line)
            line = re.sub(r"[^A-Za-z%+/' -]", " ", line)
            line = re.sub(r"\s+", " ", line).strip(" -:/")
            if len(line) >= 3:
                lines.append(line)
    text = " ".join(lines)
    if not text:
        return []

    queries: list[RetrievalQuery] = []
    folded = text.lower()
    if re.search(r"\b(fall|falls|fell|morse|patient safety|incident report)\b", folded):
        queries.append(
            RetrievalQuery(
                id="document:patient_safety_falls",
                text="Hospital patient fall incident, post-fall assessment, injury management and patient safety guidance",
                terms=["patient falls", "post-fall assessment", "injury management", "patient safety"],
                target_tests=[],
                purpose="document_context",
            )
        )
    if re.search(r"\b(discharge summary|discharge advice|discharge plan)\b", folded):
        queries.append(
            RetrievalQuery(
                id="document:discharge",
                text="How to understand a hospital discharge summary, follow-up instructions and warning signs",
                terms=["discharge summary", "follow-up", "warning signs"],
                target_tests=[],
                purpose="document_context",
            )
        )
    if re.search(r"\b(radiology|x ray|x-ray|ct scan|mri|ultrasound|impression|imaging)\b", folded):
        queries.append(
            RetrievalQuery(
                id="document:imaging",
                text="How to understand a radiology report, imaging findings and impression",
                terms=["radiology report", "imaging findings", "impression"],
                target_tests=[],
                purpose="document_context",
            )
        )

    if not queries:
        terms: list[str] = []
        for word in re.findall(r"[a-zA-Z][a-zA-Z'-]{2,}", text.lower()):
            if word not in _DOCUMENT_QUERY_STOP and word not in terms:
                terms.append(word)
            if len(terms) >= 16:
                break
        if terms:
            queries.append(
                RetrievalQuery(
                    id="document:context",
                    text="Medical report context: " + " ".join(terms),
                    terms=terms[:10],
                    target_tests=[],
                    purpose="document_context",
                )
            )
    return queries[:max_queries]

EDUCATION: dict[str, tuple[str, tuple[str, ...]]] = {
    "low_hb": ("foods rich in iron and diet for anemia", ("iron", "diet", "anemia")),
    "microcytic_low_hb": ("foods rich in iron and diet for anemia", ("iron", "diet", "anemia")),
    "glycemia_high": (
        "healthy eating, diet and physical activity for diabetes and prediabetes",
        ("diabetic diet", "diet", "physical activity"),
    ),
    "lipids_high": ("lifestyle changes and diet to lower cholesterol", ("lower cholesterol", "diet", "lifestyle")),
    "liver_enzymes_high": ("lifestyle and diet for fatty liver disease", ("fatty liver", "diet", "alcohol")),
    "uric_high": ("diet and lifestyle for gout", ("gout", "diet")),
    "tsh_high": ("living with an underactive thyroid", ("hypothyroidism", "treatment")),
    "kidney_reduced": ("protecting your kidneys with chronic kidney disease", ("kidney disease", "protect kidneys")),
}


def _direction(r: NormalizedResult) -> str | None:
    if r.interpretation == "above_range":
        return "high"
    if r.interpretation == "below_range":
        return "low"
    return None


def build_queries(results: list[NormalizedResult], catalog: Catalog, max_queries: int = 12) -> list[RetrievalQuery]:
    trusted = [r for r in results if r.is_trusted and r.analyte_code]
    directions: dict[str, set[str]] = {}
    for r in trusted:
        d = _direction(r)
        if d and r.analyte_code:
            directions.setdefault(r.analyte_code, set()).add(d)

    def has(code: str, d: str) -> bool:
        return d in directions.get(code, set())

    queries: list[RetrievalQuery] = []
    matched_patterns: list[Pattern] = []
    for p in PATTERNS:
        if all(has(c, d) for c, d in p.requires) and (not p.any_of or any(has(c, d) for c, d in p.any_of)):
            if p.id == "low_hb" and any(mp.id == "microcytic_low_hb" for mp in matched_patterns):
                continue
            matched_patterns.append(p)
            refs = [r.id for r in trusted if r.analyte_code in p.tests and _direction(r) and r.id]
            queries.append(
                RetrievalQuery(
                    id=f"pattern:{p.id}",
                    text=p.text,
                    terms=list(p.terms),
                    target_tests=list(p.tests),
                    purpose="pattern",
                    finding_refs=[x for x in refs if x],
                )
            )
    # Individual abnormal analytes (explanations of each abnormal result).
    for code, dirs in sorted(directions.items()):
        analyte = catalog.analytes[code]
        for d in sorted(dirs):
            name = analyte.name("en")
            short = [a for a in analyte.aliases if len(a) <= 6][:2]
            refs = [r.id for r in trusted if r.analyte_code == code and r.id]
            queries.append(
                RetrievalQuery(
                    id=f"abnormal:{code}:{d}",
                    text=f"What does a {d} {name} blood test result mean?",
                    terms=[name, *short, f"{d} {name.split(' (')[0].lower()}"],
                    target_tests=[code],
                    purpose="explain_abnormal",
                    finding_refs=[x for x in refs if x],
                )
            )
    # Education for matched patterns.
    for p in matched_patterns:
        if p.id in EDUCATION:
            text_q, terms = EDUCATION[p.id]
            queries.append(RetrievalQuery(id=f"education:{p.id}", text=text_q, terms=list(terms), target_tests=[], purpose="education"))
    # General test explanations for categories present (one per category).
    seen_cats: set[str] = set()
    for r in trusted:
        cat = r.category
        if cat and cat not in seen_cats:
            seen_cats.add(cat)
            label = catalog.categories.get(cat, {}).get("en", cat)
            queries.append(
                RetrievalQuery(
                    id=f"category:{cat}",
                    text=f"What is a {label} test and what is it used for?",
                    terms=[label.split(" (")[0]],
                    target_tests=[c for c, a in catalog.analytes.items() if a.category == cat][:6],
                    purpose="explain_test",
                )
            )
    # De-duplicate and cap: patterns and abnormal explanations first.
    order = {"pattern": 0, "explain_abnormal": 1, "education": 2, "explain_test": 3}
    unique: dict[str, RetrievalQuery] = {}
    for q in sorted(queries, key=lambda q: order[q.purpose]):
        unique.setdefault(q.text, q)
    return list(unique.values())[:max_queries]
