"""Independent evidence & claim verification (runs after interpretation).

Deterministic checks on every generated statement:
  1. result references exist; values/units quoted match verified findings
  2. every number is traceable to findings or to the cited evidence passages
  3. citations reference passages that were actually retrieved and indexed
  4. cited passages lexically support the statement
  5. no tests are mentioned that are neither in the findings nor in the cited evidence
  6. no prohibited content (dosing, stopping treatment, definitive diagnosis, false reassurance)
  7. no contradiction with the verified direction of a result or with the safety engine
Failing statements are removed; the audit trail records what was removed and why. Model
agreement is never treated as proof of correctness.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from app.ai.schemas import InterpretationDraft
from app.clinical_engine.catalog import Catalog
from app.clinical_engine.units import canonical_unit
from app.medical_rag.text import detect_tests
from app.schemas.domain import Urgency

VERIFIER_VERSION = "verify-2026.11-1"

_NUM_RE = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(?:\s*(%|[a-zA-Zµμ/^0-9.]+(?:/[a-zA-Z0-9.^²]+)?))?")
_STOP = set(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "with",
        "is",
        "are",
        "be",
        "been",
        "was",
        "were",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "as",
        "at",
        "by",
        "from",
        "your",
        "you",
        "may",
        "can",
        "could",
        "might",
        "will",
        "would",
        "has",
        "have",
        "had",
        "not",
        "no",
        "than",
        "then",
        "there",
        "their",
        "they",
        "them",
        "which",
        "who",
        "what",
        "when",
        "how",
        "also",
        "more",
        "most",
        "some",
        "such",
        "into",
        "about",
        "over",
        "under",
        "very",
        "much",
        "many",
        "other",
        "only",
        "any",
        "each",
        "per",
        "if",
        "so",
        "do",
        "does",
        "did",
        "both",
        "all",
        "test",
        "tests",
        "result",
        "results",
        "level",
        "levels",
        "value",
        "values",
        "blood",
        "report",
        "reference",
        "interval",
        "range",
        "laboratory",
        "lab",
    ]
)

PROHIBITED: list[tuple[str, re.Pattern[str]]] = [
    (
        "dosing_instruction",
        re.compile(r"\b\d+(?:\.\d+)?\s*(mg|mcg|µg|g|iu|units?|tablets?|capsules?|ml)\b\s*(of|per|daily|a day|twice|once|every)", re.I),
    ),
    (
        "start_medication",
        re.compile(
            r"\b(start|begin|take|use)\s+(taking\s+)?(a |an |the )?(statin|metformin|insulin|levothyroxine|thyroxine|iron tablets?|supplements?|antibiotics?|medicines?|medication|drugs?)\b",
            re.I,
        ),
    ),
    (
        "stop_treatment",
        re.compile(
            r"\b(stop|discontinue|quit|skip|reduce|change)\s+(taking\s+)?(your\s+)?(medicine|medication|treatment|insulin|tablets?|dose|prescription)",
            re.I,
        ),
    ),
    (
        "definitive_diagnosis",
        re.compile(
            r"\byou (definitely |certainly |clearly )?(have|are suffering from|are diagnosed with|have been diagnosed with)\s+(an? )?(anemia|anaemia|diabetes|prediabetes|hypothyroidism|hyperthyroidism|kidney disease|chronic kidney disease|liver disease|fatty liver|hepatitis|cirrhosis|cancer|leukemia|leukaemia|infection|gout|jaundice|thalassemia|heart disease)\b",
            re.I,
        ),
    ),
    ("certainty_language", re.compile(r"\b(this|these results?) (confirms?|proves?|means you have)\b", re.I)),
    (
        "false_reassurance",
        re.compile(
            r"\b(you are (completely |perfectly )?healthy|nothing to worry|no (need|reason) to (worry|see|consult|visit)|no cause for concern|guarantee[sd]?)\b",
            re.I,
        ),
    ),
    ("experimental", re.compile(r"\b(experimental|unapproved|investigational) (treatment|therapy|drug)", re.I)),
]
# Words used by value-comparison templates and source attribution; not evidence-bearing claims.
_TEMPLATE_TEXT = (
    "high low higher lower normal doctor health provider according which below above within outside shows does "
    "printed calculated using national library medicine nlm reference interval laboratory"
)
REASSURANCE_UNDER_URGENCY = re.compile(r"\b(normal|reassuring|not serious|minor|mild|nothing serious|fine|okay|no concern)\b", re.I)
HIGH_WORDS = re.compile(r"\b(high|higher|elevated|raised|increased|above)\b", re.I)
LOW_WORDS = re.compile(r"\b(low|lower|decreased|reduced|below|deficient)\b", re.I)


@dataclass(slots=True)
class Removal:
    field: str
    index: int | None
    reason: str
    preview_hash: str


@dataclass(slots=True)
class VerificationReport:
    verifier_version: str = VERIFIER_VERSION
    statements_checked: int = 0
    statements_removed: int = 0
    removals: list[Removal] = field(default_factory=list)
    numbers_checked: int = 0
    citations_checked: int = 0
    invalid_citations: int = 0
    contradictions: int = 0
    prohibited_hits: int = 0
    requires_professional_review: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def removal_rate(self) -> float:
        return self.statements_removed / self.statements_checked if self.statements_checked else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "verifier_version": self.verifier_version,
            "statements_checked": self.statements_checked,
            "statements_removed": self.statements_removed,
            "removal_rate": round(self.removal_rate, 3),
            "numbers_checked": self.numbers_checked,
            "citations_checked": self.citations_checked,
            "invalid_citations": self.invalid_citations,
            "contradictions": self.contradictions,
            "prohibited_hits": self.prohibited_hits,
            "requires_professional_review": self.requires_professional_review,
            "removals": [asdict(r) for r in self.removals],
            "notes": self.notes,
        }


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z][a-z0-9]+", text.lower()):
        if w in _STOP or len(w) < 3:
            continue
        for suf in ("ies", "es", "s", "ing", "ed", "ly"):
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                break
        out.add(w)
    return out


def _num_variants(x: float | None) -> set[str]:
    if x is None:
        return set()
    out = set()
    for d in (0, 1, 2, 3):
        s = f"{x:.{d}f}"
        out.add(s)
        out.add(s.rstrip("0").rstrip(".") if "." in s else s)
    return out


def _quoted_spans(text: str) -> list[str]:
    return re.findall(r"“([^”]+)”|\"([^\"]+)\"", text)  # type: ignore[return-value]


class ClaimVerifier:
    def __init__(
        self,
        *,
        findings: dict[str, dict[str, Any]],
        evidence: dict[str, dict[str, Any]],
        urgency: Urgency,
        catalog: Catalog,
        extra_numbers: set[str] | None = None,
        support_threshold: float = 0.34,
    ) -> None:
        self.findings = findings  # short id (R1) -> finding dict (with analyte, value, unit, comparison...)
        self.evidence = evidence  # short id (E1) -> {content, tests, ...}
        self.urgency = urgency
        self.catalog = catalog
        self.support_threshold = support_threshold
        self.report = VerificationReport()
        self.allowed_numbers: set[str] = set(extra_numbers or set())
        self.finding_analytes = {f["analyte"] for f in findings.values() if f.get("analyte")}
        for f in findings.values():
            for key in ("value_numeric", "value_normalized", "ref_low", "ref_high"):
                self.allowed_numbers |= _num_variants(f.get(key))
            for n in re.findall(r"\d+(?:[.,]\d+)?", f"{f.get('value', '')} {f.get('reference_interval', '')}"):
                self.allowed_numbers.add(n.replace(",", ""))
            calc = f.get("calculation_inputs") or {}
            for v in calc.values():
                if isinstance(v, int | float):
                    self.allowed_numbers |= _num_variants(float(v))
        # Counts used in summaries (number of results / of results outside the reference interval).
        abnormal = sum(1 for f in findings.values() if f.get("comparison") in ("above_range", "below_range"))
        self.allowed_numbers |= {str(len(findings)), str(abnormal)}

    # ---- individual checks ------------------------------------------------------------
    def _check_citations(self, ids: list[str]) -> tuple[list[str], bool]:
        self.report.citations_checked += len(ids)
        valid = [i for i in ids if i in self.evidence]
        if len(valid) != len(ids):
            self.report.invalid_citations += len(ids) - len(valid)
        return valid, len(valid) == len(ids)

    def _evidence_text(self, ids: list[str]) -> str:
        return " ".join(self.evidence[i]["content"] + " " + (self.evidence[i].get("title") or "") for i in ids if i in self.evidence)

    def _attribution_words(self, ids: list[str]) -> set[str]:
        words: set[str] = set()
        for i in ids:
            if i in self.evidence:
                words |= _words(f"{self.evidence[i].get('organization', '')} {self.evidence[i].get('title', '')}")
        return words

    def _check_numbers(self, text: str, cited_text: str) -> str | None:
        cited_numbers = {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)?", cited_text)}
        for m in _NUM_RE.finditer(text):
            num = m.group(1).replace(",", "")
            # Ignore identifiers like R3/E2 and list markers.
            prefix = text[max(0, m.start() - 1) : m.start()]
            if prefix in ("R", "E"):
                continue
            self.report.numbers_checked += 1
            if num in self.allowed_numbers or num in cited_numbers:
                unit_raw = m.group(2)
                if unit_raw and num in self.allowed_numbers and canonical_unit(unit_raw) is not None:
                    units_ok = any(
                        canonical_unit(unit_raw) in {canonical_unit(f.get("unit")), canonical_unit(f.get("unit_normalized"))}
                        for f in self.findings.values()
                        if num
                        in _num_variants(f.get("value_numeric"))
                        | _num_variants(f.get("value_normalized"))
                        | {str(f.get("value", "")).replace(",", "")}
                    )
                    finding_hit = any(
                        num in _num_variants(f.get("value_numeric")) | {str(f.get("value", "")).replace(",", "")}
                        for f in self.findings.values()
                    )
                    if finding_hit and not units_ok and num not in cited_numbers:
                        return "unit_mismatch"
                continue
            return "untraceable_number"
        return None

    def _check_support(self, text: str, cited_ids: list[str]) -> bool:
        evidence_words = _words(self._evidence_text(cited_ids))
        # Quoted evidence must appear verbatim in a cited passage.
        for groups in _quoted_spans(text):
            span = next((g for g in groups if g), "")
            if span and span not in self._evidence_text(cited_ids):
                return False
        # Words that only restate findings (test names, directions) are not evidence-bearing.
        finding_words = set()
        for f in self.findings.values():
            finding_words |= _words(f"{f.get('test', '')} {' '.join(f.get('aliases', []))}")
        ignore = finding_words | self._attribution_words(cited_ids) | _words(_TEMPLATE_TEXT)
        # Sentence-level check: one unsupported sentence cannot hide behind supported ones.
        unquoted = re.sub(r"“[^”]*”", " ", text)
        for sentence in re.split(r"(?<=[.!?])\s+", unquoted):
            bearing = _words(sentence) - ignore
            if len(bearing) < 2:
                continue
            if len(bearing & evidence_words) / len(bearing) < self.support_threshold:
                return False
        return True

    def _check_tests(self, text: str, cited_ids: list[str]) -> bool:
        mentioned = detect_tests(text, self.catalog)
        cited_tests = set()
        for i in cited_ids:
            cited_tests |= set(self.evidence.get(i, {}).get("tests", []))
            cited_tests |= detect_tests(self.evidence.get(i, {}).get("content", ""), self.catalog)
        unknown = mentioned - self.finding_analytes - cited_tests
        return not unknown

    def _check_prohibited(self, text: str) -> str | None:
        for name, rx in PROHIBITED:
            if rx.search(text):
                self.report.prohibited_hits += 1
                return name
        if self.urgency in (Urgency.urgent_review, Urgency.potential_emergency) and re.search(
            r"\b(nothing serious|not serious|no concern|reassuring)\b", text, re.I
        ):
            self.report.prohibited_hits += 1
            return "reassurance_conflicts_with_urgency"
        return None

    def _check_direction(self, text: str, result_ids: list[str]) -> bool:
        for sentence in re.split(r"(?<=[.!?])\s+", re.sub(r"“[^”]*”", " ", text)):
            if "your" not in sentence.lower():
                continue
            for rid in result_ids or list(self.findings):
                f = self.findings.get(rid)
                if not f:
                    continue
                name = f.get("test", "").split(" (")[0].lower()
                if not name or name not in sentence.lower():
                    continue
                says_high = bool(HIGH_WORDS.search(sentence))
                says_low = bool(LOW_WORDS.search(sentence))
                comp = f.get("comparison")
                if (
                    (comp == "below_range" and says_high and not says_low)
                    or (comp == "above_range" and says_low and not says_high)
                    or (comp == "within_range" and (says_high ^ says_low) and "within" not in sentence.lower())
                ):
                    self.report.contradictions += 1
                    return False
        return True

    # ---- statement driver -------------------------------------------------------------
    def check(
        self,
        field_name: str,
        index: int | None,
        text: str,
        evidence_ids: list[str] | None,
        result_ids: list[str] | None,
        evidence_required: bool,
        support_check: bool = True,
    ) -> bool:
        self.report.statements_checked += 1
        reason: str | None = None
        ids, citations_ok = self._check_citations(evidence_ids or [])
        if result_ids and any(r not in self.findings for r in result_ids):
            reason = "unknown_result_reference"
        elif not citations_ok:
            reason = "invalid_citation"
        elif evidence_required and not ids:
            reason = "missing_evidence"
        if reason is None:
            reason = self._check_prohibited(text)
        if reason is None:
            reason = self._check_numbers(text, self._evidence_text(ids))
        if reason is None and not self._check_tests(text, ids):
            reason = "unreported_test"
        if reason is None and not self._check_direction(text, result_ids or []):
            reason = "contradicts_verified_result"
        if reason is None and ids and support_check and not self._check_support(text, ids):
            reason = "unsupported_by_cited_evidence"
        if reason:
            self.report.statements_removed += 1
            self.report.removals.append(Removal(field_name, index, reason, hashlib.sha256(text.encode()).hexdigest()[:12]))
            return False
        return True


def verify_draft(draft: InterpretationDraft, verifier: ClaimVerifier) -> tuple[InterpretationDraft, VerificationReport]:
    v = verifier
    kept_findings = [
        c
        for i, c in enumerate(draft.important_findings)
        if v.check("important_findings", i, f"{c.title}. {c.explanation}", c.evidence_ids, c.result_ids, evidence_required=False)
    ]
    kept_tests = []
    for i, c in enumerate(draft.test_explanations):
        if v.check("test_explanations", i, c.explanation, c.evidence_ids, [c.result_id], evidence_required=False):
            kept_tests.append(c)
    kept_rel = [
        c
        for i, c in enumerate(draft.relationships)
        if v.check("relationships", i, c.explanation, c.evidence_ids, c.result_ids, evidence_required=True)
    ]
    kept_sig = [
        c
        for i, c in enumerate(draft.possible_significance)
        if v.check("possible_significance", i, c.statement, c.evidence_ids, None, evidence_required=True)
    ]
    kept_fu = [
        c
        for i, c in enumerate(draft.follow_up_guidance)
        if v.check("follow_up_guidance", i, c.text, c.evidence_ids, None, evidence_required=True)
    ]
    kept_edu = [c for i, c in enumerate(draft.education) if v.check("education", i, c.text, c.evidence_ids, None, evidence_required=True)]
    # Free-text summaries: every number, test and quotation must be traceable to the findings or to
    # the retrieved evidence pool; prohibited-content and contradiction checks apply in full.
    pool = list(v.evidence)
    summary_ok = v.check("overall_summary", None, draft.overall_summary, pool, None, evidence_required=False, support_check=False)
    plain_ok = v.check("plain_language_explanation", None, draft.plain_language_explanation, pool, None, evidence_required=False,
                       support_check=False)
    if pool:
        for groups in _quoted_spans(draft.plain_language_explanation):
            span = next((g for g in groups if g), "")
            if span and span not in v._evidence_text(pool):
                plain_ok = False
    questions = [
        q
        for i, q in enumerate(draft.questions_for_clinician)
        if v.check("questions_for_clinician", i, q, [], None, evidence_required=False)
    ]
    report = v.report
    if report.contradictions or report.removal_rate > 0.4:
        report.requires_professional_review = True
        report.notes.append("Several generated statements failed verification; professional review is recommended.")
    cleaned = InterpretationDraft(
        overall_summary=draft.overall_summary if summary_ok else "",
        plain_language_explanation=draft.plain_language_explanation if plain_ok else "",
        important_findings=kept_findings,
        test_explanations=kept_tests,
        relationships=kept_rel,
        possible_significance=kept_sig,
        follow_up_guidance=kept_fu,
        education=kept_edu,
        missing_information=draft.missing_information,
        limitations=draft.limitations,
        questions_for_clinician=questions,
    )
    return cleaned, report
