"""Evidence-extractive composer (no language model).

Used in demonstration mode and as the explicit non-LLM provider. It assembles explanations
from deterministic templates (for observed values) and verbatim sentences selected from
retrieved evidence passages (for meaning and education), each cited. It never generates
medical claims of its own. Output is labelled as non-AI in the UI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ai.schemas import (
    EducationItem,
    FindingClaim,
    Guidance,
    InterpretationDraft,
    Relationship,
    Statement,
    TestExplanation,
)

_SENT_SPLIT = re.compile(r"(?<=[.!?।॥])\s+(?=\S)")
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
        "test",
        "tests",
        "result",
        "results",
        "level",
        "levels",
        "blood",
    ]
)

TEMPLATES = {
    "en": {
        "summary_counts": "This report includes {n} verified result(s) from: {cats}.",
        "summary_abnormal": "{k} result(s) are outside the laboratory's reference interval: {names}.",
        "summary_normal": "All verified results are within the laboratory's reference intervals.",
        "summary_excluded": "{x} value(s) could not be verified and are not explained here.",
        "plain_intro": "Each result below is compared with the reference interval printed by your laboratory.",
        "value_above": "Your {name} is {value}{unit}, which is above the laboratory's reference interval ({ref}).",
        "value_below": "Your {name} is {value}{unit}, which is below the laboratory's reference interval ({ref}).",
        "value_within": "Your {name} is {value}{unit}, within the laboratory's reference interval ({ref}).",
        "value_noref": "Your {name} is {value}{unit}. The report does not show a reference interval for this test.",
        "value_calc": "Your {name} was calculated as {value}{unit} using the {formula}.",
        "finding_title_high": "{name} is higher than the reference interval",
        "finding_title_low": "{name} is lower than the reference interval",
        "source_says": "According to {org}: “{sentence}”",
        "q_cause": "What could be causing my {name} to be {direction}?",
        "q_repeat": "Do I need a repeat test or any additional tests?",
        "q_lifestyle": "Are there diet or lifestyle changes that would help in my situation?",
        "q_meds": "Could any of my current medicines affect these results?",
        "high": "high",
        "low": "low",
        "limit_extractive": "These explanations were assembled from listed source passages without an AI language model (demonstration mode). They are general information, not a personal medical interpretation.",
        "limit_no_evidence": "No supporting source passage was found for: {names}.",
        "document_summary": "This document contains no recognized results from the laboratory panels this prototype assesses. The report text records: {text}",
        "document_plain": "The statements above summarize text read from the uploaded report. General medical context and follow-up information are included only when a retrieved source supports them.",
        "document_limit": "The report is stored and its readable text is summarized, but this prototype has not assessed its clinical urgency or made a diagnosis for this document type.",
        "document_question": "Which parts of this report need follow-up with my healthcare professional?",
        "document_no_text": "No readable report text could be summarized from the extracted pages.",
    },
    "hi": {
        "summary_counts": "इस रिपोर्ट में {n} सत्यापित परिणाम हैं: {cats}।",
        "summary_abnormal": "{k} परिणाम प्रयोगशाला की संदर्भ सीमा से बाहर हैं: {names}।",
        "summary_normal": "सभी सत्यापित परिणाम प्रयोगशाला की संदर्भ सीमाओं के भीतर हैं।",
        "summary_excluded": "{x} मान(ों) की पुष्टि नहीं हो सकी, इसलिए उन्हें यहाँ नहीं समझाया गया है।",
        "plain_intro": "नीचे हर परिणाम की तुलना आपकी प्रयोगशाला द्वारा छापी गई संदर्भ सीमा से की गई है।",
        "value_above": "आपका {name} {value}{unit} है, जो प्रयोगशाला की संदर्भ सीमा ({ref}) से अधिक है।",
        "value_below": "आपका {name} {value}{unit} है, जो प्रयोगशाला की संदर्भ सीमा ({ref}) से कम है।",
        "value_within": "आपका {name} {value}{unit} है, जो प्रयोगशाला की संदर्भ सीमा ({ref}) के भीतर है।",
        "value_noref": "आपका {name} {value}{unit} है। रिपोर्ट में इस टेस्ट की संदर्भ सीमा नहीं दी गई है।",
        "value_calc": "आपका {name} {formula} से {value}{unit} गणना किया गया।",
        "finding_title_high": "{name} संदर्भ सीमा से अधिक है",
        "finding_title_low": "{name} संदर्भ सीमा से कम है",
        "source_says": "{org} के अनुसार (अंग्रेज़ी स्रोत): “{sentence}”",
        "q_cause": "मेरा {name} {direction} होने का क्या कारण हो सकता है?",
        "q_repeat": "क्या मुझे दोबारा या अतिरिक्त जाँच करानी चाहिए?",
        "q_lifestyle": "क्या मेरी स्थिति में आहार या जीवनशैली में बदलाव मदद करेंगे?",
        "q_meds": "क्या मेरी वर्तमान दवाएँ इन परिणामों को प्रभावित कर सकती हैं?",
        "high": "अधिक",
        "low": "कम",
        "limit_extractive": "ये व्याख्याएँ सूचीबद्ध स्रोतों के अंशों से बिना AI भाषा मॉडल के तैयार की गई हैं (प्रदर्शन मोड)। यह सामान्य जानकारी है, व्यक्तिगत चिकित्सा व्याख्या नहीं। स्रोत उद्धरण अंग्रेज़ी में हैं।",
        "limit_no_evidence": "इनके लिए कोई सहायक स्रोत अंश नहीं मिला: {names}।",
        "document_summary": "इस दस्तावेज़ में इस प्रोटोटाइप द्वारा आकलित प्रयोगशाला जाँचों के पहचाने गए परिणाम नहीं हैं। रिपोर्ट के पाठ में यह दर्ज है: {text}",
        "document_plain": "ऊपर के कथन अपलोड की गई रिपोर्ट के पढ़े गए पाठ का सार हैं। सामान्य चिकित्सा संदर्भ और आगे की जानकारी तभी दी गई है जब कोई प्राप्त स्रोत उसका समर्थन करता है।",
        "document_limit": "रिपोर्ट सहेजी गई है और उसके पढ़े जा सकने वाले पाठ का सार दिया गया है, लेकिन इस दस्तावेज़ प्रकार की चिकित्सकीय तात्कालिकता का आकलन या निदान नहीं किया गया है।",
        "document_question": "इस रिपोर्ट के किन हिस्सों पर मुझे अपने स्वास्थ्य विशेषज्ञ से आगे चर्चा करनी चाहिए?",
        "document_no_text": "निकाले गए पृष्ठों से पढ़ा जा सकने वाला रिपोर्ट पाठ सारांशित नहीं किया जा सका।",
    },
}


@dataclass(slots=True)
class EvidenceItem:
    key: str
    organization: str
    title: str
    heading: str | None
    content: str
    tests: list[str]
    query_ids: list[str]


def sentences(text: str) -> list[str]:
    out = []
    for para in text.split("\n"):
        para = para.lstrip("• ").strip()
        for s in _SENT_SPLIT.split(para):
            s = s.strip()
            # Skip questions, list introductions ("...may mean you have:") and fragments.
            if 30 <= len(s) <= 320 and not s.endswith(("?", ":")) and any(ch.isalpha() for ch in s[:5]):
                out.append(s)
    return out


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 2}


_WEAK = re.compile(r"\b(stands for|is short for|also called|you may have slight pain|bruising|needle|risk to having)\b", re.I)
_TREATMENT = re.compile(r"\b(mg|mcg|tablet|capsule|dose|dosage|prescri\w*|medicines?|medications?|drugs?|statins?|surgery)\b", re.I)


def best_sentence(items: list[EvidenceItem], terms: list[str], cues: list[str], exclude: set[str], *,
                  require_cue: bool = False, allow_no_term: bool = False,
                  must_contain: list[str] | None = None) -> tuple[str, EvidenceItem] | None:
    term_words = set().union(*[_words(t) for t in terms]) if terms else set()
    best: tuple[float, str, EvidenceItem] | None = None
    for item in items:
        for s in sentences(item.content):
            if s in exclude or _WEAK.search(s) or _TREATMENT.search(s):
                continue  # never surface treatment/dosing sentences or procedure trivia
            low = s.lower()
            if low.startswith(("other names", "also known")):
                continue
            if must_contain and not any(re.search(rf"\b{re.escape(c)}\b", low) for c in must_contain):
                continue
            overlap = len(_words(s) & term_words)
            cue_hits = sum(1 for c in cues if re.search(rf"\b{re.escape(c)}\b", low))
            if term_words and overlap == 0 and not allow_no_term:
                continue
            if require_cue and cue_hits == 0:
                continue
            score = overlap * 2 + cue_hits * 1.5
            if best is None or score > best[0]:
                best = (score, s, item)
    return (best[1], best[2]) if best else None


def _fmt_value(r: dict) -> tuple[str, str]:  # type: ignore[type-arg]
    unit = f" {r['unit']}" if r.get("unit") else ""
    return r["value"], unit


def compose(
    *,
    findings: list[dict],
    evidence: list[EvidenceItem],
    query_purposes: dict[str, str],
    query_tests: dict[str, list[str]],
    report_categories: list[str],
    excluded_count: int,
    missing_information: list[str],
    language: str,
    document_text: str | None = None,
) -> InterpretationDraft:
    t = TEMPLATES.get(language, TEMPLATES["en"])
    used: set[str] = set()

    def ev_for(purpose_prefix: str, code: str | None = None) -> list[EvidenceItem]:
        out = []
        for e in evidence:
            if any(q.startswith(purpose_prefix) and (code is None or code in query_tests.get(q, []) or code in q) for q in e.query_ids):
                out.append(e)
        return out

    def cite(item: EvidenceItem, sentence: str) -> str:
        used.add(sentence)
        return t["source_says"].format(org=item.organization, sentence=sentence)

    abnormal = [f for f in findings if f["comparison"] in ("above_range", "below_range")]
    document_only = not findings
    if document_only:
        snippets = sentences(document_text or "")
        snippet_text = " ".join(snippets[:3])[:680]
        if not snippet_text:
            snippet_text = t["document_no_text"]
        summary = t["document_summary"].format(text=snippet_text)
        plain = t["document_plain"]
    else:
        cats = ", ".join(report_categories) or "-"
        summary = t["summary_counts"].format(n=len(findings), cats=cats) + " "
        summary += (
            t["summary_abnormal"].format(k=len(abnormal), names=", ".join(f["test"] for f in abnormal)) if abnormal else t["summary_normal"]
        )
        if excluded_count:
            summary += " " + t["summary_excluded"].format(x=excluded_count)
        plain = t["plain_intro"]
    cat_items = ev_for("category:")
    intro = best_sentence(cat_items, [c for c in report_categories], ["used to", "measures", "checks", "help"], used)
    if intro:
        plain += " " + cite(intro[1], intro[0])

    important: list[FindingClaim] = []
    no_evidence: list[str] = []
    for f in abnormal:
        direction = "high" if f["comparison"] == "above_range" else "low"
        value, unit = _fmt_value(f)
        text = t["value_above" if direction == "high" else "value_below"].format(
            name=f["test"], value=value, unit=unit, ref=f["reference_interval"]
        )
        items = ev_for(f"abnormal:{f['analyte']}") or [e for e in evidence if f["analyte"] in e.tests]
        terms = [f["test"].split(" (")[0], *f.get("aliases", [])]
        direction_cues = (["high", "higher", "too much", "increase", "elevated", "above"] if direction == "high"
                          else ["low", "lower", "too few", "too little", "decrease", "below", "not enough"])
        meaning_cues = ["may mean", "can mean", "may be a sign", "could be a sign", "can increase", "may indicate", "is linked",
                        "can lead", "may have", "risk"]
        pick = best_sentence(items, terms, direction_cues + meaning_cues, used, require_cue=True, must_contain=direction_cues)
        ev_ids: list[str] = []
        if pick:
            text += " " + cite(pick[1], pick[0])
            ev_ids = [pick[1].key]
        else:
            no_evidence.append(f["test"])
        important.append(
            FindingClaim(
                result_ids=[f["result_id"]],
                title=t["finding_title_high" if direction == "high" else "finding_title_low"].format(name=f["test"]),
                explanation=text,
                evidence_ids=ev_ids,
            )
        )

    tests: list[TestExplanation] = []
    for f in findings:
        value, unit = _fmt_value(f)
        if f.get("calculated"):
            text = t["value_calc"].format(name=f["test"], value=value, unit=unit, formula=f.get("formula", ""))
        elif f["comparison"] == "above_range":
            text = t["value_above"].format(name=f["test"], value=value, unit=unit, ref=f["reference_interval"])
        elif f["comparison"] == "below_range":
            text = t["value_below"].format(name=f["test"], value=value, unit=unit, ref=f["reference_interval"])
        elif f["comparison"] == "within_range":
            text = t["value_within"].format(name=f["test"], value=value, unit=unit, ref=f["reference_interval"])
        else:
            text = t["value_noref"].format(name=f["test"], value=value, unit=unit)
        items = [e for e in evidence if f["analyte"] in e.tests]
        pick = best_sentence(
            items, [f["test"].split(" (")[0]] + f.get("aliases", []), ["measures", "is a", "is the", "helps", "carries", "made"], used
        )
        ev_ids = []
        if pick:
            text += " " + cite(pick[1], pick[0])
            ev_ids = [pick[1].key]
        tests.append(TestExplanation(result_id=f["result_id"], explanation=text, evidence_ids=ev_ids))

    relationships: list[Relationship] = []
    significance: list[Statement] = []
    for qid, purpose in query_purposes.items():
        if purpose != "pattern":
            continue
        items = [e for e in evidence if qid in e.query_ids]
        tests_q = query_tests.get(qid, [])
        related = [f for f in abnormal if f["analyte"] in tests_q]
        if not items or not related:
            continue
        pick = best_sentence(
            items, [r["test"].split(" (")[0] for r in related], ["may", "can", "could", "associated", "sign", "cause"], used
        )
        if pick:
            stmt = cite(pick[1], pick[0])
            if len(related) > 1:
                relationships.append(
                    Relationship(result_ids=[r["result_id"] for r in related], explanation=stmt, evidence_ids=[pick[1].key])
                )
            else:
                significance.append(Statement(statement=stmt, evidence_ids=[pick[1].key]))

    follow_up: list[Guidance] = []
    fu_items = [e for e in evidence if any(q.startswith(("abnormal:", "pattern:")) for q in e.query_ids)]
    for _ in range(2):
        pick = best_sentence(
            fu_items,
            ["provider", "doctor", "test", "treatment"],
            ["talk to", "health care provider", "may order", "more tests", "follow"],
            used,
        )
        if not pick:
            break
        follow_up.append(Guidance(text=cite(pick[1], pick[0]), evidence_ids=[pick[1].key]))

    if document_only:
        context_items = ev_for("document:")
        context_terms = sorted(_words(document_text or ""))[:24]
        for _ in range(2):
            pick = best_sentence(
                context_items,
                context_terms,
                ["follow", "assessment", "after", "care", "review", "management", "risk"],
                used,
                allow_no_term=True,
            )
            if not pick:
                break
            follow_up.append(Guidance(text=cite(pick[1], pick[0]), evidence_ids=[pick[1].key]))

    education: list[EducationItem] = []
    edu_items = [e for e in evidence if any(q.startswith("education:") for q in e.query_ids)]
    edu_cues = {
        "foods_to_consider": (
            ["foods", "eat", "rich", "include", "fiber", "vegetables", "fruits", "whole"],
            ["eat", "include", "choose", "rich in", "good sources"],
        ),
        "foods_to_limit": (
            ["limit", "avoid", "less", "cut", "saturated", "sugar", "salt", "alcohol"],
            ["limit", "avoid", "cut back", "less"],
        ),
        "lifestyle": (
            ["exercise", "physical", "activity", "weight", "smoking", "sleep", "active"],
            ["exercise", "physical activity", "lose weight", "quit smoking", "active"],
        ),
    }
    for cat, (terms, cues) in edu_cues.items():
        for _ in range(2):
            pick = best_sentence(edu_items, terms, cues, used, require_cue=True, allow_no_term=True)
            if not pick:
                break
            education.append(EducationItem(category=cat, text=cite(pick[1], pick[0]), evidence_ids=[pick[1].key]))  # type: ignore[arg-type]

    questions = []
    for f in abnormal[:3]:
        direction = t["high"] if f["comparison"] == "above_range" else t["low"]
        questions.append(t["q_cause"].format(name=f["test"], direction=direction))
    if document_only:
        questions = [t["document_question"]]
    else:
        questions += [t["q_repeat"], t["q_lifestyle"], t["q_meds"]]

    limitations = [t["limit_extractive"]]
    if document_only:
        limitations.append(t["document_limit"])
    if no_evidence:
        limitations.append(t["limit_no_evidence"].format(names=", ".join(no_evidence)))

    return InterpretationDraft(
        overall_summary=summary.strip(),
        plain_language_explanation=plain,
        important_findings=important,
        test_explanations=tests,
        relationships=relationships,
        possible_significance=significance,
        follow_up_guidance=follow_up,
        education=education,
        missing_information=list(missing_information),
        limitations=limitations,
        questions_for_clinician=questions[:6],
    )
