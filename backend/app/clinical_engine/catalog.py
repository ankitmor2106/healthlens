"""Analyte catalog: terminology normalisation (aliases → canonical analytes, LOINC) and
validated unit conversion."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz, process

from app.clinical_engine.units import canonical_unit
from app.core.config import get_settings


@dataclass(frozen=True, slots=True)
class LinearConversion:
    slope: float
    intercept: float


@dataclass(frozen=True, slots=True)
class Analyte:
    code: str
    names: dict[str, str]
    category: str
    loinc: str | None
    aliases: tuple[str, ...]
    canonical_unit: str
    units: dict[str, float]
    linear_units: dict[str, LinearConversion] = field(default_factory=dict)
    plausible_range: tuple[float, float] | None = None
    safety_relevant: bool = False

    def name(self, lang: str = "en") -> str:
        return self.names.get(lang) or self.names["en"]


@dataclass(frozen=True, slots=True)
class AnalyteMatch:
    analyte: Analyte
    score: float  # 0..100 string similarity; NOT a clinical confidence
    method: str  # exact | fuzzy


@dataclass(slots=True)
class Catalog:
    version: str
    loinc_review_status: str
    categories: dict[str, dict[str, str]]
    analytes: dict[str, Analyte]
    _alias_index: dict[str, str] = field(default_factory=dict)
    _fuzzy_choices: list[str] = field(default_factory=list)

    def get(self, code: str) -> Analyte | None:
        return self.analytes.get(code)

    def match(self, raw_name: str) -> AnalyteMatch | None:
        key = normalise_test_name(raw_name)
        if not key:
            return None
        code = self._alias_index.get(key)
        if code:
            return AnalyteMatch(self.analytes[code], 100.0, "exact")
        stripped = _strip_qualifiers(key)
        code = self._alias_index.get(stripped)
        if code:
            return AnalyteMatch(self.analytes[code], 98.0, "exact")
        # Names such as "Fasting Blood Sugar (FBS)" or "SGPT (ALT)": try the text outside and
        # inside parentheses separately; accept only if every exact hit agrees.
        outside = _SPACE_RE.sub(" ", re.sub(r"\([^)]*\)", " ", stripped)).strip(" .:-")
        inside = [p.strip() for p in re.findall(r"\(([^)]*)\)", stripped) if p.strip()]
        joined = " ".join(inside)
        for combo in (f"{outside} {joined}".strip(), f"{joined} {outside}".strip()):
            if combo in self._alias_index:
                return AnalyteMatch(self.analytes[self._alias_index[combo]], 96.0, "exact")
        if _TIMING_RE.search(joined):
            # A timing qualifier we could not place must not be dropped silently.
            return None
        hits = {self._alias_index[c] for c in [outside, *inside] if c in self._alias_index}
        if len(hits) == 1:
            return AnalyteMatch(self.analytes[hits.pop()], 96.0, "exact")
        if len(hits) > 1:
            return None
        stripped = outside or stripped
        # Fuzzy matching only for reasonably long names to avoid "k" → "ck" style errors.
        if len(stripped) < 4:
            return None
        results = process.extract(stripped, self._fuzzy_choices, scorer=fuzz.token_sort_ratio, limit=3)
        if not results:
            return None
        best_alias, best_score, _ = results[0]
        if best_score < 90:
            return None
        best_code = self._alias_index[best_alias]
        # Ambiguity guard: a competing alias of a DIFFERENT analyte within 3 points → reject.
        for alias, score, _ in results[1:]:
            if self._alias_index[alias] != best_code and best_score - score < 3:
                return None
        return AnalyteMatch(self.analytes[best_code], float(best_score), "fuzzy")

    def convert(self, analyte: Analyte, value: Decimal, raw_unit: str | None) -> tuple[Decimal, str] | None:
        """Convert ``value`` in ``raw_unit`` to the analyte's canonical unit.

        Returns None when the unit is unknown or no validated conversion exists. Values are
        never converted between different analytes.
        """
        token = canonical_unit(raw_unit)
        if token is None:
            return None
        if token in analyte.units:
            factor = Decimal(str(analyte.units[token]))
            return (value * factor, analyte.canonical_unit)
        if token in analyte.linear_units:
            lin = analyte.linear_units[token]
            return (value * Decimal(str(lin.slope)) + Decimal(str(lin.intercept)), analyte.canonical_unit)
        return None

    def implausible(self, analyte: Analyte, canonical_value: Decimal) -> bool:
        if analyte.plausible_range is None:
            return False
        lo, hi = analyte.plausible_range
        return not (Decimal(str(lo)) <= canonical_value <= Decimal(str(hi)))


_TIMING_RE = re.compile(r"\b(fasting|pp|post|prandial|random|hr|hour|hours|2h)\b")
_PUNCT_RE = re.compile(r"[^a-z0-9%+\-/(). :]")
_SPACE_RE = re.compile(r"\s+")
_QUALIFIER_RE = re.compile(
    r"\((?:serum|plasma|whole blood|blood|edta|calculated|calc|direct|hplc|enzymatic|"
    r"colorimetric|photometry|cmia|clia|eclia|immunoassay|method[^)]*|automated|"
    r"by [^)]*|god-pod|god pod|hexokinase|spectrophotometry|jaffe|ifcc|ngsp)\)"
)


def normalise_test_name(raw: str) -> str:
    s = raw.lower().strip()
    s = s.replace("haem", "hem").replace("–", "-").replace("—", "-")
    s = _PUNCT_RE.sub(" ", s)
    s = _SPACE_RE.sub(" ", s).strip(" .:-")
    return s


def _strip_qualifiers(key: str) -> str:
    s = _QUALIFIER_RE.sub(" ", key)
    s = re.sub(r"\b(serum|plasma|s\.|level|levels|test)\b", " ", s)
    s = _SPACE_RE.sub(" ", s).strip(" .:-")
    return s


def load_catalog(path: Path) -> Catalog:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    analytes: dict[str, Analyte] = {}
    alias_index: dict[str, str] = {}
    for item in data["analytes"]:
        linear = {k: LinearConversion(float(v["slope"]), float(v["intercept"])) for k, v in (item.get("linear_units") or {}).items()}
        pr = item.get("plausible_range")
        analyte = Analyte(
            code=item["code"],
            names=dict(item["names"]),
            category=item["category"],
            loinc=item.get("loinc"),
            aliases=tuple(item.get("aliases", [])),
            canonical_unit=item["canonical_unit"],
            units={str(k): float(v) for k, v in (item.get("units") or {}).items()},
            linear_units=linear,
            plausible_range=(float(pr[0]), float(pr[1])) if pr else None,
            safety_relevant=bool(item.get("safety_relevant", False)),
        )
        if analyte.code in analytes:
            raise ValueError(f"duplicate analyte code {analyte.code}")
        analytes[analyte.code] = analyte
        for alias in (*analyte.aliases, analyte.names["en"], analyte.code.replace("_", " ")):
            key = normalise_test_name(alias)
            existing = alias_index.get(key)
            if existing and existing != analyte.code:
                raise ValueError(f"alias {alias!r} maps to both {existing} and {analyte.code}")
            alias_index[key] = analyte.code
    catalog = Catalog(
        version=str(data["catalog_version"]),
        loinc_review_status=str(data.get("loinc_review_status", "unknown")),
        categories=data["categories"],
        analytes=analytes,
        _alias_index=alias_index,
        _fuzzy_choices=[a for a in alias_index if len(a) >= 4],
    )
    return catalog


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    settings = get_settings()
    return load_catalog(settings.kb_path(settings.analyte_catalog_file))
