"""Domain models passed between pipeline stages (JSON-serialisable)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Urgency(StrEnum):
    lower_apparent_urgency = "lower_apparent_urgency"
    non_emergency_review = "non_emergency_review"
    urgent_review = "urgent_review"
    potential_emergency = "potential_emergency"
    unable_to_assess = "unable_to_assess"


# Display/escalation priority (higher wins). "Unable to assess" outranks routine review so the
# system never defaults to lower urgency when it cannot assess reliably.
URGENCY_PRIORITY: dict[Urgency, int] = {
    Urgency.lower_apparent_urgency: 1,
    Urgency.non_emergency_review: 2,
    Urgency.unable_to_assess: 3,
    Urgency.urgent_review: 4,
    Urgency.potential_emergency: 5,
}

URGENCY_STATE_NUMBER: dict[Urgency, int] = {
    Urgency.lower_apparent_urgency: 1,
    Urgency.non_emergency_review: 2,
    Urgency.urgent_review: 3,
    Urgency.potential_emergency: 4,
    Urgency.unable_to_assess: 5,
}


def max_urgency(*levels: Urgency | None) -> Urgency:
    present = [lv for lv in levels if lv is not None]
    if not present:
        return Urgency.unable_to_assess
    return max(present, key=lambda lv: URGENCY_PRIORITY[lv])


class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float
    page_width: float | None = None
    page_height: float | None = None


class RawResult(BaseModel):
    """A candidate test row produced by the document intelligence engine."""

    original_name: str
    raw_value_text: str
    unit_text: str | None = None
    reference_text: str | None = None
    flag_text: str | None = None
    method: str | None = None
    specimen: str | None = None
    page_number: int
    row_index: int
    line_text: str
    bbox: BBox | None = None
    value_bbox: BBox | None = None
    extraction_source: str
    extraction_confidence: float = Field(ge=0, le=1)
    verification_status: str = "unverified"
    verification_notes: list[dict[str, Any]] = Field(default_factory=list)
    ocr_suspicions: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedResult(BaseModel):
    id: str | None = None  # DB id once persisted
    analyte_code: str | None = None
    normalized_name: str | None = None
    loinc_code: str | None = None
    category: str | None = None
    original_name: str
    raw_value_text: str
    value_numeric: float | None = None
    value_operator: str | None = None
    qualitative_value: str | None = None
    unit_original: str | None = None
    unit_normalized: str | None = None
    value_normalized: float | None = None
    reference_range_text: str | None = None
    reference_kind: str | None = None
    ref_low: float | None = None
    ref_high: float | None = None
    ref_low_normalized: float | None = None
    ref_high_normalized: float | None = None
    lab_flag: str | None = None
    interpretation: str = "unknown"
    verification_status: str = "unverified"
    verification_notes: list[dict[str, Any]] = Field(default_factory=list)
    ocr_suspicions: list[dict[str, Any]] = Field(default_factory=list)
    extraction_source: str = "native_text"
    extraction_confidence: float | None = None
    is_calculated: bool = False
    calculation: dict[str, Any] | None = None
    page_number: int | None = None
    row_index: int | None = None
    bbox: dict[str, Any] | None = None
    method: str | None = None
    specimen: str | None = None
    measured_at: date | None = None
    safety_relevant: bool = False

    @property
    def is_trusted(self) -> bool:
        return self.verification_status in ("verified", "user_confirmed")

    @property
    def is_abnormal(self) -> bool:
        return self.interpretation in ("above_range", "below_range")


class Inconsistency(BaseModel):
    type: str
    analytes: list[str]
    severity: str  # extraction_suspect | informational
    message: str


class PatientContext(BaseModel):
    age_years: int | None = None
    sex: str | None = None
    pregnancy_status: str = "unknown"
    known_conditions: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    symptom_check_completed: bool = False
    report_date: date | None = None
    report_age_days: int | None = None
    results_are_current: bool | None = None


class SafetyReason(BaseModel):
    rule_id: str
    rule_version: int = 1
    urgency: Urgency
    message: str
    result_id: str | None = None
    analyte_code: str | None = None
    value_display: str | None = None
    kind: str  # value_rule | symptom | context | report_age | coverage | verification


class RuleEvaluation(BaseModel):
    rule_id: str
    rule_version: int
    triggered: bool
    urgency: Urgency | None = None
    result_id: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    explanation: str | None = None


class ClarificationItem(BaseModel):
    id: str
    kind: str  # confirm_value | missing_context
    result_id: str | None = None
    analyte_code: str | None = None
    test_name: str | None = None
    read_value: str | None = None
    candidate_value: str | None = None
    unit: str | None = None
    page_number: int | None = None
    reason: str
    safety_relevant: bool = False


class SafetyAssessment(BaseModel):
    urgency: Urgency
    state_number: int
    reasons: list[SafetyReason] = Field(default_factory=list)
    evaluations: list[RuleEvaluation] = Field(default_factory=list)
    recommended_action: str
    headline: str
    emergency_instructions: list[str] = Field(default_factory=list)
    offer_facility_search: bool = False
    facility_search_type: str | None = None  # emergency | urgent_care | routine
    unverified_safety_values: list[ClarificationItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    symptom_check_recommended: bool = True
    ruleset_version: str
    rules_review_status: str
    language: str = "en"
