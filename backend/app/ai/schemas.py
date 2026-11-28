"""Structured output contract for the AI interpretation engine.

The model produces ONLY explanatory content. Urgency, next action, safety warnings, values and
citations metadata are owned by deterministic backend components and are never taken from the
model.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EducationCategory = Literal["precautions", "foods_to_consider", "foods_to_limit", "lifestyle", "follow_up", "warning_signs"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FindingClaim(_Strict):
    result_ids: list[str]
    title: str = Field(max_length=200)
    explanation: str = Field(max_length=1200)
    evidence_ids: list[str]


class TestExplanation(_Strict):
    result_id: str
    explanation: str = Field(max_length=900)
    evidence_ids: list[str]


class Relationship(_Strict):
    result_ids: list[str]
    explanation: str = Field(max_length=900)
    evidence_ids: list[str]


class Statement(_Strict):
    statement: str = Field(max_length=700)
    evidence_ids: list[str]


class Guidance(_Strict):
    text: str = Field(max_length=600)
    evidence_ids: list[str]


class EducationItem(_Strict):
    category: EducationCategory
    text: str = Field(max_length=500)
    evidence_ids: list[str]


class InterpretationDraft(_Strict):
    overall_summary: str = Field(max_length=1200)
    plain_language_explanation: str = Field(max_length=2500)
    important_findings: list[FindingClaim] = Field(default_factory=list)
    test_explanations: list[TestExplanation] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    possible_significance: list[Statement] = Field(default_factory=list)
    follow_up_guidance: list[Guidance] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    questions_for_clinician: list[str] = Field(default_factory=list)


def _arr(items: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": items}


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR = {"type": "string"}
IDS = _arr(STR)

# Hand-written JSON Schema (subset supported by structured-output APIs).
INTERPRETATION_JSON_SCHEMA: dict[str, Any] = _obj(
    {
        "overall_summary": STR,
        "plain_language_explanation": STR,
        "important_findings": _arr(_obj({"result_ids": IDS, "title": STR, "explanation": STR, "evidence_ids": IDS})),
        "test_explanations": _arr(_obj({"result_id": STR, "explanation": STR, "evidence_ids": IDS})),
        "relationships": _arr(_obj({"result_ids": IDS, "explanation": STR, "evidence_ids": IDS})),
        "possible_significance": _arr(_obj({"statement": STR, "evidence_ids": IDS})),
        "follow_up_guidance": _arr(_obj({"text": STR, "evidence_ids": IDS})),
        "education": _arr(
            _obj(
                {
                    "category": {"type": "string", "enum": list(EducationCategory.__args__)},  # type: ignore[attr-defined]
                    "text": STR,
                    "evidence_ids": IDS,
                }
            )
        ),
        "missing_information": _arr(STR),
        "limitations": _arr(STR),
        "questions_for_clinician": _arr(STR),
    }
)
