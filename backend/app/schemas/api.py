"""Request/response models for the public REST API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.consent_versions import AI_PROCESSING_CONSENT_VERSION

T = TypeVar("T")


class Page(BaseModel, Generic[T]):  # noqa: UP046 - pydantic generic model
    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None
    correlation_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# ---- auth ----------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)
    accept_terms: bool
    accept_privacy: bool
    acknowledge_research_prototype: bool
    language: Literal["en", "hi"] = "en"

    @field_validator("accept_terms", "accept_privacy", "acknowledge_research_prototype")
    @classmethod
    def _must_accept(cls, v: bool) -> bool:
        if not v:
            raise ValueError("must be accepted")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    email: EmailStr


class TokenRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ResetPasswordRequest(BaseModel):
    token: str | None = Field(default=None, max_length=200)
    password: str = Field(min_length=10, max_length=128)


class SessionRequest(BaseModel):
    access_token: str = Field(max_length=4096)
    refresh_token: str = Field(max_length=4096)
    expires_in: int = 3600


class UserOut(BaseModel):
    id: str
    email: str | None
    role: str


class AuthResponse(BaseModel):
    user: UserOut | None = None
    requires_email_verification: bool = False
    csrf_token: str | None = None


# ---- profile -------------------------------------------------------------------------
class ProfileOut(BaseModel):
    id: str
    email: str | None
    display_name: str | None
    date_of_birth: date | None
    sex: str | None
    pregnancy_status: str
    known_conditions: list[str]
    role: str
    language: str
    theme: str
    reduced_motion: bool
    consents: dict[str, bool]


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    sex: Literal["female", "male", "intersex", "prefer_not_to_say"] | None = None
    pregnancy_status: Literal["pregnant", "not_pregnant", "unknown", "not_applicable"] | None = None
    known_conditions: list[str] | None = Field(default=None, max_length=20)
    language: Literal["en", "hi"] | None = None
    theme: Literal["system", "light", "dark"] | None = None
    reduced_motion: bool | None = None

    @field_validator("known_conditions")
    @classmethod
    def _conditions(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        return [c.strip()[:60] for c in v if c.strip()]

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v: date | None) -> date | None:
        if v and (v > date.today() or v.year < 1900):
            raise ValueError("invalid date of birth")
        return v


FamilyRelationship = Literal["parent", "partner", "child", "sibling", "grandparent", "other"]
ProfileSex = Literal["female", "male", "intersex", "prefer_not_to_say"]
ProfilePregnancyStatus = Literal["pregnant", "not_pregnant", "unknown", "not_applicable"]


class FamilyMemberOut(BaseModel):
    id: str
    display_name: str
    relationship: FamilyRelationship
    date_of_birth: date | None
    sex: ProfileSex | None
    pregnancy_status: ProfilePregnancyStatus
    known_conditions: list[str]
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class FamilyMemberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=120)
    relationship: FamilyRelationship
    date_of_birth: date | None = None
    sex: ProfileSex | None = None
    pregnancy_status: ProfilePregnancyStatus = "unknown"
    known_conditions: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name is required")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _family_dob(cls, v: date | None) -> date | None:
        if v and (v > date.today() or v.year < 1900):
            raise ValueError("invalid date of birth")
        return v

    @field_validator("known_conditions")
    @classmethod
    def _family_conditions(cls, v: list[str]) -> list[str]:
        return [c.strip()[:60] for c in v if c.strip()]


class FamilyMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, max_length=120)
    relationship: FamilyRelationship | None = None
    date_of_birth: date | None = None
    sex: ProfileSex | None = None
    pregnancy_status: ProfilePregnancyStatus | None = None
    known_conditions: list[str] | None = Field(default=None, max_length=20)

    @field_validator("display_name")
    @classmethod
    def _update_display_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("name is required")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _update_family_dob(cls, v: date | None) -> date | None:
        if v and (v > date.today() or v.year < 1900):
            raise ValueError("invalid date of birth")
        return v

    @field_validator("known_conditions")
    @classmethod
    def _update_family_conditions(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        return [c.strip()[:60] for c in v if c.strip()]


class ConsentUpdate(BaseModel):
    consent_type: Literal[
        "terms_of_use", "privacy_policy", "medical_data_processing", "ai_processing", "location_use", "research_prototype_acknowledgement"
    ]
    granted: bool
    version: str = Field(default=AI_PROCESSING_CONSENT_VERSION, max_length=20)


class MembershipUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: Literal["free", "premium", "personal"]


class MembershipOut(BaseModel):
    tier: Literal["free", "premium", "personal"] = "free"
    preview: bool = True


class CareRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: Literal["consultation", "personal_care"] = "consultation"
    provider_type: Literal["physician", "dietitian"] | None = None
    visit_mode: Literal["video", "in_person"] | None = None
    preferred_at: datetime | None = None
    family_member_id: UUID | None = None
    note: str | None = Field(default=None, max_length=1000)


class CareRequestOut(BaseModel):
    id: str
    request_type: str
    provider_type: str | None
    visit_mode: str | None
    preferred_at: datetime | None
    family_member_id: str | None
    family_member_name: str | None = None
    note: str | None
    status: str
    created_at: datetime


class CarePlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    family_member_id: UUID | None = None
    title: str = Field(min_length=1, max_length=100)
    focus: str = Field(min_length=1, max_length=300)
    daily_calorie_target: int | None = Field(default=None, ge=1, le=10000)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("title", "focus")
    @classmethod
    def _trim_plan_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("this field is required")
        return value


class CarePlanOut(BaseModel):
    id: str
    family_member_id: str | None
    family_member_name: str | None = None
    title: str
    focus: str
    daily_calorie_target: int | None
    note: str | None
    updated_at: datetime


class WellnessLogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    family_member_id: UUID | None = None
    log_date: date
    steps: int | None = Field(default=None, ge=0, le=100000)
    sleep_minutes: int | None = Field(default=None, ge=0, le=1440)
    water_ml: int | None = Field(default=None, ge=0, le=10000)
    mood: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=500)


class WellnessLogOut(BaseModel):
    id: str
    family_member_id: str | None
    family_member_name: str | None = None
    log_date: date
    steps: int | None
    sleep_minutes: int | None
    water_ml: int | None
    mood: int | None
    note: str | None
    updated_at: datetime


class DeleteConfirmation(BaseModel):
    confirm: Literal["DELETE"]


# ---- reports -------------------------------------------------------------------------
class JobOut(BaseModel):
    id: str
    report_id: str
    status: str
    current_stage: str
    stages: list[dict[str, Any]]
    preliminary_urgency: str | None
    clarification_items: list[dict[str, Any]]
    error_code: str | None
    error_message: str | None
    orchestrator: str
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class ReportOut(BaseModel):
    id: str
    display_name: str
    mime_type: str
    file_size_bytes: int
    page_count: int | None
    upload_source: str
    report_date: date | None
    report_type: str | None
    lab_name: str | None
    extraction_method: str | None
    status: str
    is_demo: bool
    created_at: datetime
    family_member_id: str | None = None
    family_member_name: str | None = None
    urgency_level: str | None = None
    latest_job: JobOut | None = None


class UploadResponse(BaseModel):
    report: ReportOut
    job: JobOut | None
    duplicate: bool = False


class ReportContextUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symptoms: list[str] = Field(default_factory=list, max_length=20)
    symptom_check_completed: bool = True
    results_are_current: bool | None = None
    pregnancy_status: Literal["pregnant", "not_pregnant", "unknown", "not_applicable"] | None = None


class ClarificationAction(BaseModel):
    row_index: int | None = None
    result_id: str | None = None
    action: Literal["confirm", "correct", "exclude"]
    value: str | None = Field(default=None, max_length=40)

    @field_validator("value")
    @classmethod
    def _value(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        import re

        if not re.fullmatch(r"[<>]?\s*\d+(?:[.,]\d+)?", v):
            raise ValueError("enter a number exactly as printed on the report")
        return v


class ClarifyRequest(BaseModel):
    items: list[ClarificationAction] = Field(default_factory=list, max_length=60)
    skip_remaining: bool = False


class FacilitySearchRequest(BaseModel):
    care_type: Literal["emergency", "urgent_care", "routine"] = "urgent_care"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    query_text: str | None = Field(default=None, max_length=80)
    location_consent: bool = False


class FeedbackRequest(BaseModel):
    analysis_id: str | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    category: Literal["general", "accuracy", "clarity", "safety_concern", "bug"] = "general"
    comment: str | None = Field(default=None, max_length=2000)


# ---- internal ------------------------------------------------------------------------
class InternalFailRequest(BaseModel):
    error_code: str = Field(max_length=60)
    message: str = Field(default="Processing failed.", max_length=300)


class InternalErrorReport(BaseModel):
    workflow: str = Field(max_length=100)
    node: str | None = Field(default=None, max_length=100)
    execution_id: str | None = Field(default=None, max_length=100)
    job_id: str | None = None
    error_message: str | None = Field(default=None, max_length=1000)
    attempt: int = 0


class InternalIngestRequest(BaseModel):
    source_id: str | None = None
    mode: Literal["ingest", "update_check"] = "ingest"
    from_snapshot: bool = False


class ReviewRequest(BaseModel):
    decision: Literal["approved", "rejected", "needs_changes"]
    review_type: Literal["editorial", "clinical"] = "editorial"
    reviewer_label: str = Field(min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
