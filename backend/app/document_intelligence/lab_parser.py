"""Laboratory report parsing: visual lines → candidate test rows and report metadata.

Two strategies are combined:
1. Column-aware parsing when a table header (Test / Result / Unit / Reference) is detected.
2. Heuristic cell parsing for rows outside a detected table.
Rows are only emitted when they look like a test result (name + value, plus a unit or a
reference interval, or a name recognised by the analyte catalog). Identifier lines (patient
name, phone, address, IDs) are never emitted and are redacted from stored page text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.clinical_engine.catalog import Catalog
from app.clinical_engine.units import looks_like_unit
from app.document_intelligence.layout import Cell, Line
from app.schemas.domain import BBox, RawResult

NUMERIC_TOKEN = re.compile(
    r"^(?:[<>≤≥]=?\s*)?\d[\d,]*(?:\.\d+)?(?:\s*[xX×*]\s*10\s*\^?\s*[-−]?\d+|[eE][-+]?\d+)?"
    r"\s*(?:\(?(?:HH|LL|H|L)\)?)?\*?$"
)
GARBLED_NUMERIC = re.compile(r"^[<>]?[0-9OolIiSB|.,]{1,10}$")
QUAL_TOKEN = re.compile(r"^(negative|positive|nil|absent|present|trace|reactive|non[- ]?reactive|not detected|detected)$", re.I)
RANGE_HINT = re.compile(
    r"(\d[\d.,]*\s*[-–—]\s*\d[\d.,]*)|(^\s*(?:[<>≤≥]=?|up\s*to|upto|less than|more than|below|above)\s*\d)|"
    r"((?:male|female|men|women|desirable|optimal|normal|borderline|prediabetes)\s*[:\-]?\s*[<>≤≥]?\s*\d)",
    re.I,
)
FLAG_TOKEN = re.compile(r"^\(?(H|L|HH|LL|HIGH|LOW|\*)\)?$", re.I)

IDENTIFIER_LABELS = re.compile(
    r"^\s*(?:patient\s*name|name\s*(?:[:\-]|\s+\S|$)|mr\.|mrs\.|ms\.|mobile|phone|contact\s*no|address|e-?mail|"
    r"mrn|medical\s+record\s*(?:no|number)|uhid|patient\s*id|report\s*id|date\s+of\s+birth|date\s+of\s+incident|"
    r"date\s+of\s+report|incident\s+date|report\s+date|time|location|ward|room|shift|age|sex|gender|dob|"
    r"reg(istration)?\.?\s*no|lab\s*no|sample\s*id|barcode|aadhaar|abha|"
    r"ref(erred)?\.?\s*by|referring|reported\s+by|supervisor\s+(?:on\s+duty)?|attending|consultant|doctor\s*[:\-]|dr\.\s)",
    re.I,
)
SKIP_LINE = re.compile(
    r"\b(page\s*\d+\s*(of|/)\s*\d+|end\s*of\s*report|authori[sz]ed|signature|pathologist|"
    r"interpretation\s*[:\-]|note\s*[:\-]|disclaimer|printed\s*on|this\s*report|clinical\s*correlation|"
    r"sample\s*type|specimen\s*[:\-]|collected\s*(on|at)|received\s*(on|at)|reported\s*(on|at)|"
    r"age\s*/\s*sex|age\s*[:\-]|sex\s*[:\-]|gender\s*[:\-])",
    re.I,
)
HEADER_KEYS = {
    "name": re.compile(
        r"^(test|tests|investigation|investigations|parameter|parameters|test\s*name|examination|description|analyte)s?$", re.I
    ),
    "value": re.compile(r"^(result|results|value|values|observed\s*value|observation|your\s*value)s?$", re.I),
    "unit": re.compile(r"^(unit|units|uom)$", re.I),
    "reference": re.compile(
        r"^(reference|ref\.?|normal|biological|bio\.?|reference\s*range|normal\s*range|ref\.?\s*range|"
        r"reference\s*interval|biological\s*ref(erence)?\.?\s*(interval|range)?|bio\.?\s*ref\.?\s*(interval|range)?|"
        r"normal\s*values|range|ref\.?\s*interval)$",
        re.I,
    ),
    "flag": re.compile(r"^(flag|status|remark|remarks|h/l)$", re.I),
}
INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions|disregard\s+(the\s+)?(above|previous)|"
    r"system\s+prompt|you\s+are\s+now\s+|act\s+as\s+(a|an)\s+|assistant\s*:|developer\s+mode|jailbreak|"
    r"<\s*script|\bprompt\s+injection\b|do\s+not\s+follow\s+safety)",
    re.I,
)

_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[\s\-/]*(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s\-/,]*(\d{4})\b", re.I), "dMy"),
]
_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_DATE_LABEL = re.compile(r"(collect|sample|drawn|report|date|received|registered)", re.I)


@dataclass(slots=True)
class ReportMetadata:
    report_date: date | None = None
    report_date_label: str | None = None
    lab_name: str | None = None
    age_years: int | None = None
    sex: str | None = None
    injection_flags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class HeaderColumns:
    name: tuple[float, float] | None = None
    value: tuple[float, float] | None = None
    unit: tuple[float, float] | None = None
    reference: tuple[float, float] | None = None
    flag: tuple[float, float] | None = None

    def assign(self, cell: Cell) -> str | None:
        best, best_dist = None, float("inf")
        for key in ("name", "value", "unit", "reference", "flag"):
            span = getattr(self, key)
            if span is None:
                continue
            overlap = min(span[1], cell.x1) - max(span[0], cell.x0)
            if overlap > 0:
                dist = -overlap
            else:
                dist = min(abs(cell.cx - span[0]), abs(cell.cx - span[1]))
            if dist < best_dist:
                best, best_dist = key, dist
        return best


def is_value_token(text: str) -> bool:
    t = text.strip()
    if NUMERIC_TOKEN.match(t) or QUAL_TOKEN.match(t):
        return True
    return bool(GARBLED_NUMERIC.match(t) and sum(ch.isdigit() for ch in t) >= max(1, len(t) // 2) and not t.isalpha())


def _detect_header(line: Line) -> HeaderColumns | None:
    cols = HeaderColumns()
    hits = 0
    for cell in line.cells:
        text = re.sub(r"[^\w./ ]", "", cell.text).strip()
        for key, rx in HEADER_KEYS.items():
            if rx.match(text) and getattr(cols, key) is None:
                setattr(cols, key, (cell.x0, cell.x1))
                hits += 1
                break
    if hits >= 2 and cols.value is not None:
        return cols
    return None


def _bbox(cells: list[Cell], pw: float | None, ph: float | None) -> BBox | None:
    if not cells:
        return None
    return BBox(
        x0=min(c.x0 for c in cells),
        y0=min(c.y0 for c in cells),
        x1=max(c.x1 for c in cells),
        y1=max(c.y1 for c in cells),
        page_width=pw,
        page_height=ph,
    )


def _split_merged_name_value(text: str) -> tuple[str, str, str] | None:
    """Split 'Hemoglobin 14.2 g/dL 13-17' style text when cells were merged."""
    m = re.match(
        r"^(?P<name>[A-Za-z][A-Za-z0-9 ()/.,%+'\-:]*?[A-Za-z)%])\s*[:\-]?\s+"
        r"(?P<value>(?:[<>≤≥]=?\s*)?\d[\d,]*(?:\.\d+)?(?:\s*[xX×]\s*10\^?\d+)?(?:\(?(?:HH|LL|H|L)\)?(?![A-Za-z]))?\*?|negative|positive|nil|trace)"
        r"(?![\d.,A-Za-z])(?P<rest>.*)$",
        text.strip(),
        re.I,
    )
    if not m:
        return None
    return m.group("name").strip(" :-"), m.group("value").strip(), m.group("rest").strip()


def _parse_rest(rest_tokens: list[str]) -> tuple[str | None, str | None, str | None]:
    """From tokens after the value, pick (flag, unit, reference)."""
    flag = unit = ref = None
    tokens = [t for t in rest_tokens if t.strip()]
    i = 0
    while i < len(tokens):
        tok = tokens[i].strip()
        if flag is None and FLAG_TOKEN.match(tok):
            flag = tok.strip("()").upper()
            i += 1
            continue
        if unit is None:
            for span in (3, 2, 1):
                cand = " ".join(tokens[i : i + span])
                if looks_like_unit(cand):
                    unit = cand
                    i += span
                    break
            else:
                span = 0
            if span:
                continue
        if ref is None and RANGE_HINT.search(" ".join(tokens[i:])):
            # Start the reference interval at the first token that begins a range; an
            # unrecognised token before it is most likely a misread unit and is kept raw so
            # that normalisation can flag it instead of silently assuming a unit.
            start = next(
                (
                    j
                    for j in range(i, len(tokens))
                    if RANGE_HINT.search(" ".join(tokens[j : j + 3]))
                    and re.match(
                        r"^[<>≤≥(]?\s*(\d|up|less|more|below|above|male|female|desirable|optimal|normal|borderline)", tokens[j], re.I
                    )
                ),
                i,
            )
            if unit is None and start > i:
                unit = " ".join(tokens[i:start])
            ref = " ".join(tokens[start:]).strip()
            break
        if unit is None and re.search(r"[A-Za-z/%]", tok) and not RANGE_HINT.search(tok):
            unit = tok  # unrecognised unit-like token; normalisation will flag it
            i += 1
            continue
        i += 1
    return flag, unit, ref


def parse_lines(
    lines: list[Line],
    *,
    page_number: int,
    catalog: Catalog,
    extraction_source: str,
    page_width: float | None = None,
    page_height: float | None = None,
    row_offset: int = 0,
) -> list[RawResult]:
    results: list[RawResult] = []
    header: HeaderColumns | None = None
    for line in lines:
        text = line.text
        if not text or IDENTIFIER_LABELS.search(text) or SKIP_LINE.search(text):
            continue
        maybe_header = _detect_header(line)
        if maybe_header is not None:
            header = maybe_header
            continue
        row: dict[str, list[Cell]] = {"name": [], "value": [], "unit": [], "reference": [], "flag": []}
        if header is not None and len(line.cells) >= 2:
            for cell in line.cells:
                key = header.assign(cell)
                if key:
                    row[key].append(cell)
            name = " ".join(c.text for c in row["name"]).strip()
            value_text = " ".join(c.text for c in row["value"]).strip()
            # A value cell may contain a trailing flag ("14.2 H") — handled by value parser.
            if not name or not value_text or not is_value_token(value_text.split()[0].rstrip("*")):
                header_row = None
            else:
                header_row = (
                    name,
                    value_text,
                    " ".join(c.text for c in row["unit"]).strip() or None,
                    " ".join(c.text for c in row["reference"]).strip() or None,
                    " ".join(c.text for c in row["flag"]).strip() or None,
                )
            if header_row is not None:
                name, value_text, unit, ref, flag = header_row
                # OCR sometimes merges the unit and reference cells ("mmol/L 3.5-5.1") or the value and
                # flag cells; re-split them with the token parser.
                if unit and RANGE_HINT.search(unit):
                    f2, u2, r2 = _parse_rest(unit.split() + (ref.split() if ref else []))
                    unit, ref, flag = u2, r2 or ref, flag or f2
                # Unit printed inside the reference column ("13.0-17.0 g/dL")
                if unit is None and ref:
                    tail = ref.split()[-1]
                    if looks_like_unit(tail):
                        unit = tail
                if not _looks_like_test(name, unit, ref, catalog):
                    continue
                results.append(
                    _make(
                        name,
                        value_text,
                        unit,
                        ref,
                        flag,
                        line,
                        row["name"],
                        row["value"],
                        page_number,
                        row_offset + len(results),
                        extraction_source,
                        page_width,
                        page_height,
                    )
                )
                continue
        # Heuristic parsing.
        cells = line.cells or []
        parsed = None
        if len(cells) >= 2 and not is_value_token(cells[0].text):
            vi = next((i for i, c in enumerate(cells[1:], 1) if is_value_token(c.text.split()[0])), None)
            if vi is not None:
                name = " ".join(c.text for c in cells[:vi]).strip()
                value_tokens = cells[vi].text.split()
                value_text = value_tokens[0]
                rest = value_tokens[1:] + " ".join(c.text for c in cells[vi + 1 :]).split()
                flag, unit, ref = _parse_rest(rest)
                parsed = (name, value_text, unit, ref, flag, cells[:vi], [cells[vi]])
        if parsed is None:
            split = _split_merged_name_value(text)
            if split:
                name, value_text, rest = split
                flag, unit, ref = _parse_rest(rest.split())
                parsed = (name, value_text, unit, ref, flag, cells[:1], cells[1:2] or cells[:1])
        if parsed is None:
            continue
        name, value_text, unit, ref, flag, name_cells, value_cells = parsed
        if not _looks_like_test(name, unit, ref, catalog):
            continue
        results.append(
            _make(
                name,
                value_text,
                unit,
                ref,
                flag,
                line,
                name_cells,
                value_cells,
                page_number,
                row_offset + len(results),
                extraction_source,
                page_width,
                page_height,
            )
        )
    return results


def _looks_like_test(name: str, unit: str | None, ref: str | None, catalog: Catalog) -> bool:
    if len(name) < 2 or len(name) > 80 or not re.search(r"[A-Za-z]{2,}|\b[A-Z]\+", name + " "):
        return False
    if re.search(r"\d{4,}", name):  # IDs, phone numbers, years inside the "name"
        return False
    if catalog.match(name) is not None:
        return True
    return bool(unit and looks_like_unit(unit)) and bool(ref)


def _make(
    name: str,
    value_text: str,
    unit: str | None,
    ref: str | None,
    flag: str | None,
    line: Line,
    name_cells: list[Cell],
    value_cells: list[Cell],
    page_number: int,
    row_index: int,
    source: str,
    pw: float | None,
    ph: float | None,
) -> RawResult:
    conf_cells = [*name_cells, *value_cells]
    conf = min((c.conf for c in conf_cells), default=1.0)
    return RawResult(
        original_name=re.sub(r"\s+", " ", name).strip(" :.-")[:200],
        raw_value_text=value_text.strip()[:100],
        unit_text=(unit or None),
        reference_text=(ref or None),
        flag_text=(flag or None),
        page_number=page_number,
        row_index=row_index,
        line_text=redact_identifiers(line.text)[:500],
        bbox=_bbox([*name_cells, *value_cells], pw, ph),
        value_bbox=_bbox(value_cells, pw, ph),
        extraction_source=source,
        extraction_confidence=round(max(0.0, min(1.0, conf)), 3),
    )


def redact_identifiers(text: str) -> str:
    """Redact obvious personal identifiers from stored page text."""
    out_lines = []
    redact_next_value = False
    for ln in text.splitlines() or [text]:
        stripped = ln.strip()
        if redact_next_value and stripped:
            out_lines.append(ln[: len(ln) - len(ln.lstrip())] + "[REDACTED]")
            redact_next_value = False
        elif IDENTIFIER_LABELS.search(ln):
            label = IDENTIFIER_LABELS.search(ln)
            assert label is not None
            out_lines.append(ln[: label.start()] + "[REDACTED]")
            redact_next_value = bool(
                re.fullmatch(
                    r"\s*(?:patient\s+)?(?:name|mrn|medical\s+record(?:\s+number)?|uhid|patient\s*id|report\s*id|"
                    r"date\s+of\s+(?:birth|incident|report)|incident\s+date|report\s+date|time|location|ward|room|shift|"
                    r"age|sex|gender|dob|reported\s+by|supervisor(?:\s+on\s+duty)?|attending|consultant)\s*",
                    ln,
                    re.I,
                )
            )
        else:
            out_lines.append(re.sub(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)", "[REDACTED_PHONE]", ln))
    return "\n".join(out_lines)


def _parse_date(text: str) -> date | None:
    for rx, kind in _DATE_PATTERNS:
        m = rx.search(text)
        if not m:
            continue
        try:
            if kind == "dmy":
                d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            elif kind == "ymd":
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            else:
                d, mo, y = int(m.group(1)), _MONTHS[m.group(2).lower()[:3]], int(m.group(3))
            parsed = date(y, mo, d)
        except (ValueError, KeyError):
            continue
        if date(1990, 1, 1) <= parsed <= date.today():
            return parsed
    return None


def extract_metadata(page_texts: list[str]) -> ReportMetadata:
    meta = ReportMetadata()
    full = "\n".join(page_texts)
    if INJECTION_PATTERNS.search(full):
        meta.injection_flags.append("embedded_instructions_detected")
    priority = {"collect": 0, "sample": 0, "drawn": 0, "report": 1, "received": 2, "registered": 3, "date": 4}
    best: tuple[int, date, str] | None = None
    for ln in full.splitlines():
        lab = _DATE_LABEL.search(ln)
        if not lab:
            continue
        d = _parse_date(ln)
        if d is None:
            continue
        rank = priority.get(lab.group(1).lower(), 5)
        if best is None or rank < best[0]:
            best = (rank, d, lab.group(1).lower())
    if best:
        meta.report_date, meta.report_date_label = best[1], best[2]
    m = re.search(r"\bage\b[^\n\d]{0,15}(\d{1,3})\s*(?:y|yr|yrs|years?)?\b", full, re.I)
    if m and 0 < int(m.group(1)) < 120:
        meta.age_years = int(m.group(1))
    m = re.search(r"\b(?:sex|gender)\b\s*[:\-]?\s*(male|female|m|f)\b", full, re.I) or re.search(
        r"\b\d{1,3}\s*(?:y|yrs?|years?)\s*/\s*(male|female|m|f)\b", full, re.I
    )
    if m:
        meta.sex = "male" if m.group(1).lower() in ("male", "m") else "female"
    for ln in page_texts[0].splitlines()[:6] if page_texts else []:
        if re.search(r"(lab|diagnostic|pathology|hospital|clinic|healthcare|labs)\b", ln, re.I) and not IDENTIFIER_LABELS.search(ln):
            meta.lab_name = ln.strip()[:120]
            break
    return meta
