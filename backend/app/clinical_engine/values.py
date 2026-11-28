"""Deterministic parsing of laboratory result values, flags and reference intervals.

Design rules:
* Original text is always preserved by the caller; parsing never mutates it.
* Ambiguous input (e.g. possible OCR character confusion, comma-decimal ambiguity) is parsed
  only into a *candidate* and reported as a suspicion — never silently "fixed".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

QUALITATIVE_TERMS = {
    "negative": "negative",
    "neg": "negative",
    "nil": "negative",
    "absent": "negative",
    "not detected": "not_detected",
    "non reactive": "non_reactive",
    "non-reactive": "non_reactive",
    "positive": "positive",
    "pos": "positive",
    "present": "positive",
    "detected": "detected",
    "reactive": "reactive",
    "trace": "trace",
    "normal": "normal",
    "abnormal": "abnormal",
}

_OPERATORS = {"<": "<", ">": ">", "≤": "<=", "≥": ">=", "<=": "<=", ">=": ">=", "=<": "<=", "=>": ">="}
_WORD_OPERATORS = {
    "less than": "<",
    "below": "<",
    "under": "<",
    "upto": "<=",
    "up to": "<=",
    "till": "<=",
    "more than": ">",
    "greater than": ">",
    "above": ">",
    "over": ">",
}

# Characters commonly confused by OCR inside numbers.
_OCR_DIGIT_MAP = {
    "O": "0",
    "o": "0",
    "D": "0",
    "Q": "0",
    "I": "1",
    "l": "1",
    "|": "1",
    "i": "1",
    "S": "5",
    "s": "5",
    "B": "8",
    "Z": "2",
    "z": "2",
    "G": "6",
    "g": "9",
}

_NUM = r"\d+(?:[.,]\d+)*"
_SCI_RE = re.compile(
    r"^(?P<mant>\d+(?:\.\d+)?)\s*(?:[x×*]\s*10\s*(?:\^|\*\*|e)?\s*(?P<exp>[-−]?\d{1,2})|e(?P<exp2>[-+]?\d{1,2}))$",
    re.IGNORECASE,
)
_SUPERSCRIPT_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_INDIAN_GROUPING = re.compile(r"^\d{1,2}(,\d{2})*,\d{3}(\.\d+)?$")
_WESTERN_GROUPING = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$")
_FLAG_RE = re.compile(r"(?<![A-Za-z])(HH|LL|H|L|HIGH|LOW|CRITICAL|CRIT|ABNORMAL|A)(?![A-Za-z])\*?$|\*+$", re.IGNORECASE)


@dataclass(slots=True)
class ParsedValue:
    raw: str
    numeric: Decimal | None = None
    operator: str | None = None  # None means "=" (exact)
    qualitative: str | None = None
    flag: str | None = None
    suspicions: list[dict[str, str]] = field(default_factory=list)
    unreadable: bool = False

    @property
    def is_numeric(self) -> bool:
        return self.numeric is not None


@dataclass(slots=True)
class ReferenceRange:
    raw: str
    low: Decimal | None = None
    high: Decimal | None = None
    low_inclusive: bool = True
    high_inclusive: bool = True
    kind: str = "interval"  # interval | upper_only | lower_only | multiple | sex_specific | qualitative | unparsed
    by_sex: dict[str, ReferenceRange] = field(default_factory=dict)
    categories: list[dict[str, str]] = field(default_factory=list)
    unit_hint: str | None = None

    @property
    def usable(self) -> bool:
        return self.low is not None or self.high is not None


def _to_decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def parse_number(token: str) -> tuple[Decimal | None, list[dict[str, str]]]:
    """Parse a numeric token (thousands separators, scientific notation)."""
    suspicions: list[dict[str, str]] = []
    t = token.strip().translate(_SUPERSCRIPT_DIGITS).replace("−", "-").replace(" ", "")
    if not t:
        return None, suspicions
    m = _SCI_RE.match(t)
    if m:
        mant = _to_decimal(m.group("mant"))
        exp = m.group("exp") or m.group("exp2")
        if mant is not None and exp is not None:
            return mant * (Decimal(10) ** int(exp.replace("−", "-"))), suspicions
    neg = t.startswith("-")
    if neg:
        t = t[1:]
    if "," in t:
        if _INDIAN_GROUPING.match(t) or _WESTERN_GROUPING.match(t):
            t = t.replace(",", "")
        elif re.fullmatch(r"\d+,\d{1,2}", t):
            suspicions.append({"type": "comma_decimal_ambiguous", "detail": "comma may be a decimal separator"})
            t = t.replace(",", ".")
        else:
            suspicions.append({"type": "irregular_separator", "detail": "unusual digit grouping"})
            t = t.replace(",", "")
    if t.count(".") > 1:
        suspicions.append({"type": "multiple_decimal_points", "detail": "more than one decimal point"})
        return None, suspicions
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", t):
        return None, suspicions
    value = _to_decimal(t)
    if value is not None and neg:
        value = -value
    return value, suspicions


def _ocr_candidate(token: str) -> str | None:
    if not token or not any(ch.isdigit() for ch in token):
        return None
    if all(ch.isdigit() or ch in ".," for ch in token):
        return None
    letters = [ch for ch in token if not (ch.isdigit() or ch in ".,")]
    if len(letters) > 2 or any(ch not in _OCR_DIGIT_MAP for ch in letters):
        return None
    return "".join(_OCR_DIGIT_MAP.get(ch, ch) for ch in token)


def parse_value(raw: str) -> ParsedValue:
    pv = ParsedValue(raw=raw)
    text = raw.strip()
    if not text or text in {"-", "--", "---", "NA", "N/A", "na", "n/a"}:
        pv.unreadable = True
        return pv
    # Trailing / leading lab flags: "13.5 H", "H 13.5", "13.5*", "13.5 (H)"
    t = re.sub(r"\(\s*(H|L|HH|LL|HIGH|LOW)\s*\)", r" \1", text, flags=re.IGNORECASE).strip()
    fm = _FLAG_RE.search(t)
    if fm:
        token = fm.group(0).strip().upper().rstrip("*")
        pv.flag = {"HIGH": "H", "LOW": "L", "CRIT": "CRITICAL"}.get(token, token) or "*"
        t = t[: fm.start()].strip()
    lead = re.match(r"^(HH|LL|H|L)\s+(?=[<>≤≥]?\s*\d)", t)
    if lead:
        pv.flag = lead.group(1)
        t = t[lead.end() :]
    low = t.lower().strip(" .")
    if low in QUALITATIVE_TERMS:
        pv.qualitative = QUALITATIVE_TERMS[low]
        return pv
    for word, op in _WORD_OPERATORS.items():
        if low.startswith(word + " "):
            pv.operator = op
            t = t[len(word) :].strip()
            break
    om = re.match(r"^(<=|>=|=<|=>|<|>|≤|≥)\s*", t)
    if om:
        pv.operator = _OPERATORS[om.group(1)]
        t = t[om.end() :]
    number, susp = parse_number(t)
    pv.suspicions.extend(susp)
    if number is None:
        candidate = _ocr_candidate(t.replace(" ", ""))
        if candidate is not None:
            cand_value, _ = parse_number(candidate)
            if cand_value is not None:
                pv.suspicions.append(
                    {
                        "type": "ocr_character_confusion",
                        "detail": f"letters inside a number; possible reading {cand_value}",
                        "candidate": str(cand_value),
                    }
                )
        pv.unreadable = True
        return pv
    pv.numeric = number
    return pv


def _parse_interval(text: str) -> ReferenceRange | None:
    t = text.strip().strip("()[]").strip()
    t = t.replace("–", "-").replace("—", "-").replace("−", "-")
    t = re.sub(r"(\d)\s+to\s+(\d)", r"\1 - \2", t, flags=re.IGNORECASE)
    m = re.match(rf"^({_NUM})\s*-\s*({_NUM})(?:\s*(.*))?$", t)
    if m:
        lo, _ = parse_number(m.group(1))
        hi, _ = parse_number(m.group(2))
        if lo is not None and hi is not None and lo <= hi:
            return ReferenceRange(raw=text, low=lo, high=hi, kind="interval", unit_hint=(m.group(3) or None))
    m = re.match(rf"^(<=|>=|=<|=>|<|>|≤|≥)\s*({_NUM})(?:\s*(.*))?$", t)
    if m:
        op = _OPERATORS[m.group(1)]
        val, _ = parse_number(m.group(2))
        if val is None:
            return None
        if op in ("<", "<="):
            return ReferenceRange(raw=text, high=val, high_inclusive=(op == "<="), kind="upper_only", unit_hint=m.group(3) or None)
        return ReferenceRange(raw=text, low=val, low_inclusive=(op == ">="), kind="lower_only", unit_hint=m.group(3) or None)
    low = t.lower()
    for word, op in _WORD_OPERATORS.items():
        if low.startswith(word):
            val, _ = parse_number(t[len(word) :].strip().split(" ")[0])
            if val is None:
                return None
            if op in ("<", "<="):
                return ReferenceRange(raw=text, high=val, high_inclusive=(op == "<="), kind="upper_only")
            return ReferenceRange(raw=text, low=val, low_inclusive=(op == ">="), kind="lower_only")
    return None


_SEX_RE = re.compile(
    r"(?P<sex>male|female|men|women|m|f)\s*[:\-]?\s*(?P<range>(?:<=|>=|<|>|≤|≥)?\s*\d[\d.,]*\s*(?:-\s*\d[\d.,]*)?)",
    re.IGNORECASE,
)
_CATEGORY_RE = re.compile(
    r"(?P<label>optimal|desirable|normal|near optimal|borderline(?: high)?|high|very high|low|"
    r"normal range|prediabetes|pre-diabetes|diabetes|diabetic|non[- ]diabetic|good control|"
    r"fair control|poor control|deficient|insufficient|sufficient)\s*[:\-]?\s*"
    r"(?P<range>(?:<=|>=|<|>|≤|≥)?\s*\d[\d.,]*\s*(?:-\s*\d[\d.,]*)?)",
    re.IGNORECASE,
)
_NORMAL_LABELS = {"optimal", "desirable", "normal", "normal range", "non diabetic", "non-diabetic", "sufficient"}


def parse_reference_range(raw: str | None) -> ReferenceRange | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    low = text.lower()
    if low.strip(" .") in QUALITATIVE_TERMS:
        return ReferenceRange(raw=text, kind="qualitative")
    simple = _parse_interval(text)
    if simple is not None:
        return simple
    sex_matches = list(_SEX_RE.finditer(text))
    if len(sex_matches) >= 2:
        rr = ReferenceRange(raw=text, kind="sex_specific")
        for sm in sex_matches:
            sex = "male" if sm.group("sex").lower() in ("male", "men", "m") else "female"
            sub = _parse_interval(sm.group("range"))
            if sub is not None:
                rr.by_sex[sex] = sub
        if rr.by_sex:
            return rr
    cats = list(_CATEGORY_RE.finditer(text))
    if len(cats) >= 2:
        rr = ReferenceRange(raw=text, kind="multiple")
        for cm in cats:
            rr.categories.append({"label": cm.group("label").lower(), "range": cm.group("range").strip()})
        for c in rr.categories:
            if c["label"] in _NORMAL_LABELS:
                sub = _parse_interval(c["range"])
                if sub is not None:
                    rr.low, rr.high = sub.low, sub.high
                    rr.low_inclusive, rr.high_inclusive = sub.low_inclusive, sub.high_inclusive
                    break
        return rr
    return ReferenceRange(raw=text, kind="unparsed")


def resolve_for_patient(rr: ReferenceRange | None, sex: str | None) -> ReferenceRange | None:
    """Pick the applicable interval for sex-specific ranges; None when it cannot be resolved."""
    if rr is None:
        return None
    if rr.kind == "sex_specific":
        if sex in ("male", "female") and sex in rr.by_sex:
            return rr.by_sex[sex]
        return None
    return rr


def interpret(value: ParsedValue, rr: ReferenceRange | None) -> str:
    """Compare a value with a reference interval: within_range | above_range | below_range |
    no_reference | not_numeric | qualitative | unknown. Purely arithmetic; no clinical meaning."""
    if value.qualitative is not None:
        return "qualitative"
    if value.numeric is None:
        return "not_numeric"
    if rr is None or not rr.usable:
        return "no_reference"
    v = value.numeric
    op = value.operator
    lo, hi = rr.low, rr.high
    if op in ("<", "<="):
        # True value is at or below v.
        if lo is not None and (v < lo or (v == lo and op == "<")):
            return "below_range"
        if hi is not None and v <= hi and (lo is None or v >= lo):
            return "within_range" if lo is None or v > lo else "unknown"
        return "unknown"
    if op in (">", ">="):
        if hi is not None and (v > hi or (v == hi and op == ">")):
            return "above_range"
        if lo is not None and v >= lo and (hi is None):
            return "within_range"
        return "unknown"
    if lo is not None and (v < lo if rr.low_inclusive else v <= lo):
        return "below_range"
    if hi is not None and (v > hi if rr.high_inclusive else v >= hi):
        return "above_range"
    return "within_range"
