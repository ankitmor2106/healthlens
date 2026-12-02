"""SQLAlchemy ORM mappings for the SQL migrations in ``database/migrations``.

The SQL files are the source of truth (Supabase-compatible); these classes map onto them and
are checked against the live schema by ``tests/integration/test_schema_mapping.py``.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------------------------------
# auth schema (local shim / Supabase managed)
# ---------------------------------------------------------------------------------------
class AuthUser(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "auth"}

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(Text)
    encrypted_password: Mapped[str | None] = mapped_column(Text)
    email_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_app_meta_data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    raw_user_meta_data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    failed_login_attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sign_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class LocalToken(Base):
    __tablename__ = "local_tokens"
    __table_args__ = {"schema": "auth"}

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id"))
    purpose: Mapped[str] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------------------------------
# User data
# ---------------------------------------------------------------------------------------
class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    display_name: Mapped[str | None] = mapped_column(Text)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[str | None] = mapped_column(Text)
    pregnancy_status: Mapped[str] = mapped_column(Text, server_default="unknown")
    known_conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    role: Mapped[str] = mapped_column(Text, server_default="user")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class UserPreferences(Base):
    __tablename__ = "user_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    language: Mapped[str] = mapped_column(Text, server_default="en")
    theme: Mapped[str] = mapped_column(Text, server_default="system")
    reduced_motion: Mapped[bool] = mapped_column(Boolean, server_default="false")
    email_notifications: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class FamilyMember(Base):
    __tablename__ = "family_members"
    __table_args__ = (UniqueConstraint("id", "user_id", name="family_members_id_user_id_key"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"))
    display_name: Mapped[str] = mapped_column(Text)
    relationship: Mapped[str] = mapped_column(Text)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[str | None] = mapped_column(Text)
    pregnancy_status: Mapped[str] = mapped_column(Text, server_default="unknown")
    known_conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class UserMembership(Base):
    __tablename__ = "user_memberships"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"), primary_key=True)
    tier: Mapped[str] = mapped_column(Text, server_default="free")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class CareRequest(Base):
    __tablename__ = "care_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_member_id", "user_id"],
            ["family_members.id", "family_members.user_id"],
            name="care_requests_family_owner_fk",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"))
    family_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    request_type: Mapped[str] = mapped_column(Text)
    provider_type: Mapped[str | None] = mapped_column(Text)
    visit_mode: Mapped[str | None] = mapped_column(Text)
    preferred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="requested")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class CarePlan(Base):
    __tablename__ = "care_plans"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_member_id", "user_id"],
            ["family_members.id", "family_members.user_id"],
            name="care_plans_family_owner_fk",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"))
    family_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    title: Mapped[str] = mapped_column(Text)
    focus: Mapped[str] = mapped_column(Text)
    daily_calorie_target: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = _created()
    created_at: Mapped[datetime] = _created()


class WellnessLog(Base):
    __tablename__ = "wellness_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_member_id", "user_id"],
            ["family_members.id", "family_members.user_id"],
            name="wellness_logs_family_owner_fk",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("auth.users.id", ondelete="CASCADE"))
    family_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    log_date: Mapped[date] = mapped_column(Date)
    steps: Mapped[int | None] = mapped_column(Integer)
    sleep_minutes: Mapped[int | None] = mapped_column(Integer)
    water_ml: Mapped[int | None] = mapped_column(Integer)
    mood: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class Consent(Base):
    __tablename__ = "consents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    consent_type: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    granted: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------------------------------
# Medical records
# ---------------------------------------------------------------------------------------
class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_member_id", "user_id"],
            ["family_members.id", "family_members.user_id"],
            name="reports_family_member_owner_fk",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    family_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    display_name: Mapped[str] = mapped_column(Text)
    storage_path: Mapped[str] = mapped_column(Text)
    mime_type: Mapped[str] = mapped_column(Text)
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    upload_source: Mapped[str] = mapped_column(Text, server_default="file")
    report_date: Mapped[date | None] = mapped_column(Date)
    report_type: Mapped[str | None] = mapped_column(Text)
    lab_name: Mapped[str | None] = mapped_column(Text)
    extraction_method: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="uploaded")
    context: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class ReportPage(Base):
    __tablename__ = "report_pages"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("reports.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    page_number: Mapped[int] = mapped_column(Integer)
    extraction_method: Mapped[str] = mapped_column(Text)
    ocr_engine: Mapped[str | None] = mapped_column(Text)
    width: Mapped[float | None] = mapped_column(Float)
    height: Mapped[float | None] = mapped_column(Float)
    rotation_applied: Mapped[int] = mapped_column(Integer, server_default="0")
    deskew_angle: Mapped[float | None] = mapped_column(Float)
    mean_confidence: Mapped[float | None] = mapped_column(Float)
    char_count: Mapped[int] = mapped_column(Integer, server_default="0")
    quality_flags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    text_content: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class ExtractedTestResult(Base):
    __tablename__ = "extracted_test_results"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("reports.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    page_number: Mapped[int | None] = mapped_column(Integer)
    row_index: Mapped[int | None] = mapped_column(Integer)
    analyte_code: Mapped[str | None] = mapped_column(Text)
    original_name: Mapped[str] = mapped_column(Text)
    normalized_name: Mapped[str | None] = mapped_column(Text)
    loinc_code: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    raw_value_text: Mapped[str] = mapped_column(Text)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric)
    value_operator: Mapped[str | None] = mapped_column(Text)
    qualitative_value: Mapped[str | None] = mapped_column(Text)
    unit_original: Mapped[str | None] = mapped_column(Text)
    unit_normalized: Mapped[str | None] = mapped_column(Text)
    value_normalized: Mapped[Decimal | None] = mapped_column(Numeric)
    reference_range_text: Mapped[str | None] = mapped_column(Text)
    ref_low: Mapped[Decimal | None] = mapped_column(Numeric)
    ref_high: Mapped[Decimal | None] = mapped_column(Numeric)
    ref_low_normalized: Mapped[Decimal | None] = mapped_column(Numeric)
    ref_high_normalized: Mapped[Decimal | None] = mapped_column(Numeric)
    lab_flag: Mapped[str | None] = mapped_column(Text)
    specimen: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str | None] = mapped_column(Text)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    extraction_confidence: Mapped[float | None] = mapped_column(Float)
    extraction_source: Mapped[str] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(Text, server_default="unverified")
    verification_notes: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    ocr_suspicions: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    interpretation: Mapped[str | None] = mapped_column(Text)
    is_calculated: Mapped[bool] = mapped_column(Boolean, server_default="false")
    calculation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    measured_at: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _created()


class ReportAnalysisJob(Base):
    __tablename__ = "report_analysis_jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("reports.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    current_stage: Mapped[str] = mapped_column(Text, server_default="validate")
    stages: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    stage_outputs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    attempt: Mapped[int] = mapped_column(Integer, server_default="0")
    idempotency_key: Mapped[str] = mapped_column(Text)
    orchestrator: Mapped[str] = mapped_column(Text, server_default="worker")
    workflow_version: Mapped[str | None] = mapped_column(Text)
    preliminary_urgency: Mapped[str | None] = mapped_column(Text)
    clarification_items: Mapped[list[Any]] = mapped_column(JSONB, server_default="[]")
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    locked_by: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportAnalysis(Base):
    __tablename__ = "report_analyses"

    id: Mapped[uuid.UUID] = _uuid_pk()
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("reports.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    status: Mapped[str] = mapped_column(Text)
    urgency_level: Mapped[str] = mapped_column(Text)
    safety: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    interpretation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    education: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    verification_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    report_type: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, server_default="en")
    generation_mode: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    rules_version: Mapped[str | None] = mapped_column(Text)
    knowledge_version: Mapped[str | None] = mapped_column(Text)
    embedding_model: Mapped[str | None] = mapped_column(Text)
    reranker_model: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default="false")
    requires_professional_review: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _created()


class AnalysisFinding(Base):
    __tablename__ = "analysis_findings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    analysis_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("report_analyses.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    result_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    analyte_code: Mapped[str | None] = mapped_column(Text)
    finding_type: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    evidence_status: Mapped[str] = mapped_column(Text, server_default="not_required")
    display_order: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[datetime] = _created()


class AnalysisCitation(Base):
    __tablename__ = "analysis_citations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    analysis_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("report_analyses.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    evidence_key: Mapped[str] = mapped_column(Text)
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    document_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_organization: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    excerpt: Mapped[str] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text)
    evidence_category: Mapped[str | None] = mapped_column(Text)
    retrieval_rank: Mapped[int | None] = mapped_column(Integer)
    rerank_score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------------------------------
# Medical RAG
# ---------------------------------------------------------------------------------------
class MedicalSource(Base):
    __tablename__ = "medical_sources"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    organization: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(Text)
    reuse_terms: Mapped[str] = mapped_column(Text)
    authority_tier: Mapped[int] = mapped_column(Integer)
    evidence_category: Mapped[str] = mapped_column(Text)
    jurisdiction: Mapped[str] = mapped_column(Text, server_default="global")
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="false")
    registry_version: Mapped[str] = mapped_column(Text)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class KnowledgeIngestionJob(Base):
    __tablename__ = "knowledge_ingestion_jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    source_id: Mapped[str | None] = mapped_column(Text, ForeignKey("medical_sources.id"))
    trigger: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text, server_default="ingest")
    status: Mapped[str] = mapped_column(Text, server_default="running")
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    review_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MedicalDocument(Base):
    __tablename__ = "medical_documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    source_id: Mapped[str] = mapped_column(Text, ForeignKey("medical_sources.id"))
    external_id: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    publication_date: Mapped[date | None] = mapped_column(Date)
    last_reviewed_date: Mapped[date | None] = mapped_column(Date)
    guideline_version: Mapped[str | None] = mapped_column(Text)
    specialty: Mapped[str | None] = mapped_column(Text)
    associated_tests: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    population: Mapped[str] = mapped_column(Text, server_default="general_adult")
    jurisdiction: Mapped[str] = mapped_column(Text, server_default="global")
    evidence_category: Mapped[str] = mapped_column(Text)
    authority_tier: Mapped[int] = mapped_column(Integer)
    license: Mapped[str] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text, server_default="staged")
    status: Mapped[str] = mapped_column(Text, server_default="staged")
    content_hash: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    language: Mapped[str] = mapped_column(Text, server_default="en")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = _created()
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    raw_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class MedicalDocumentChunk(Base):
    __tablename__ = "medical_document_chunks"

    id: Mapped[uuid.UUID] = _uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("medical_documents.id"))
    chunk_index: Mapped[int] = mapped_column(Integer)
    section_heading: Mapped[str | None] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer)
    associated_tests: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    content_hash: Mapped[str] = mapped_column(Text)
    # Generated column maintained by PostgreSQL; never written by the application.
    fts: Mapped[Any] = mapped_column(TSVECTOR, Computed("generated by database", persisted=True), deferred=True)
    created_at: Mapped[datetime] = _created()


class MedicalEmbedding(Base):
    __tablename__ = "medical_embeddings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    chunk_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("medical_document_chunks.id"))
    model_name: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    dimensions: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[Any] = mapped_column(Vector())
    created_at: Mapped[datetime] = _created()


class KnowledgeReviewRecord(Base):
    __tablename__ = "knowledge_review_records"

    id: Mapped[uuid.UUID] = _uuid_pk()
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("medical_documents.id"))
    reviewer_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reviewer_label: Mapped[str] = mapped_column(Text)
    review_type: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------------------------------
# Clinical safety
# ---------------------------------------------------------------------------------------
class ClinicalRule(Base):
    __tablename__ = "clinical_rules"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    rule_type: Mapped[str] = mapped_column(Text)
    analyte_code: Mapped[str | None] = mapped_column(Text)
    active_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()


class ClinicalRuleVersion(Base):
    __tablename__ = "clinical_rule_versions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    rule_id: Mapped[str] = mapped_column(Text, ForeignKey("clinical_rules.id"))
    version: Mapped[int] = mapped_column(Integer)
    ruleset_version: Mapped[str] = mapped_column(Text)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source_reference: Mapped[str] = mapped_column(Text)
    population: Mapped[str] = mapped_column(Text)
    applicability: Mapped[str] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class ClinicalRuleEvaluation(Base):
    __tablename__ = "clinical_rule_evaluations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    report_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    rule_id: Mapped[str] = mapped_column(Text)
    rule_version: Mapped[int] = mapped_column(Integer)
    ruleset_version: Mapped[str] = mapped_column(Text)
    triggered: Mapped[bool] = mapped_column(Boolean)
    urgency_level: Mapped[str | None] = mapped_column(Text)
    result_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    explanation: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------------------
class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_type: Mapped[str] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text)
    resource_type: Mapped[str | None] = mapped_column(Text)
    resource_id: Mapped[str | None] = mapped_column(Text)
    correlation_id: Mapped[str | None] = mapped_column(Text)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, server_default="{}")
    created_at: Mapped[datetime] = _created()


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    rating: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(Text, server_default="general")
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    suite: Mapped[str] = mapped_column(Text)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
