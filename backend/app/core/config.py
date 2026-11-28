"""Application configuration.

All configuration is environment-driven and validated at startup. Values are split into
browser-safe settings (exposed through ``/api/v1/config/public``) and server-only secrets,
which must never be returned to clients or logged.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class AppEnv(StrEnum):
    development = "development"
    test = "test"
    production = "production"


class ConfigurationError(RuntimeError):
    """Raised when required configuration is missing or inconsistent."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        env_ignore_empty=True,  # `KEY=` in .env means "not configured", not an empty secret
    )

    # ---- Runtime ---------------------------------------------------------------------------
    app_env: AppEnv = AppEnv.development
    app_name: str = "HealthLens AI"
    app_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8000"
    demo_mode: bool = False
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000"

    # ---- Database --------------------------------------------------------------------------
    database_url: SecretStr = SecretStr("postgresql+psycopg://localhost:5432/healthlens")
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # When true, user-scoped DB sessions switch to the ``authenticated`` role so Postgres
    # Row Level Security is enforced in addition to application-level ownership checks.
    db_enforce_rls: bool = True

    # ---- Authentication --------------------------------------------------------------------
    auth_provider: Literal["local", "supabase"] = "local"
    supabase_url: str | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None  # legacy HS256 projects; JWKS used otherwise
    local_jwt_secret: SecretStr = SecretStr("dev-only-change-me-dev-only-change-me-0000")
    access_token_ttl_seconds: int = 3600
    refresh_token_ttl_seconds: int = 60 * 60 * 24 * 14
    require_email_verification: bool = True
    cookie_secure: bool = False
    google_oauth_enabled: bool = False

    # ---- Email (local auth provider) -------------------------------------------------------
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str = "HealthLens AI <no-reply@healthlens.local>"
    dev_mailbox_dir: Path = REPO_ROOT / ".dev-mailbox"

    # ---- Storage ---------------------------------------------------------------------------
    storage_backend: Literal["local", "supabase"] = "local"
    storage_bucket: str = "medical-reports"
    local_storage_dir: Path = REPO_ROOT / ".data" / "storage"
    storage_encryption_key: SecretStr | None = None  # Fernet key for local encrypted storage
    signed_url_ttl_seconds: int = 300

    # ---- Upload limits ---------------------------------------------------------------------
    max_upload_bytes: int = 10 * 1024 * 1024
    max_pdf_pages: int = 20
    max_image_pixels: int = 40_000_000

    # ---- Processing / orchestration --------------------------------------------------------
    orchestrator: Literal["worker", "n8n"] = "worker"
    embedded_worker: bool = True
    worker_poll_seconds: float = 1.5
    job_stage_max_attempts: int = 3
    job_stale_after_seconds: int = 300
    n8n_webhook_url: str | None = None
    internal_webhook_secret: SecretStr | None = None
    internal_signature_max_skew_seconds: int = 300

    # ---- OCR -------------------------------------------------------------------------------
    ocr_primary_engine: Literal["paddle", "tesseract", "auto"] = "auto"
    ocr_secondary_engine: Literal["tesseract", "paddle", "none"] = "tesseract"
    ocr_render_dpi: int = 200

    # ---- AI --------------------------------------------------------------------------------
    ai_provider: Literal["anthropic", "gemini", "extractive"] = "extractive"
    ai_api_key: SecretStr | None = None
    ai_model: str = "claude-opus-5-5"
    # Comma-separated models tried in order when the primary model is overloaded or rate-limited (Gemini).
    ai_fallback_models: str = ""
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_max_retries: int = 2
    ai_timeout_seconds: float = 120.0
    ai_send_identifiers: bool = False  # never send identifiers unless explicitly authorized

    # ---- Medical RAG -----------------------------------------------------------------------
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_backend: Literal["sentence_transformers", "hashing"] = "sentence_transformers"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    # Off by default: on the retrieval benchmark both MS-MARCO MiniLM and bge-reranker-base reduced
    # precision vs. hybrid RRF alone (see docs/evaluation.md). Re-evaluate when the knowledge base changes.
    reranker_enabled: bool = False
    hf_cache_dir: Path | None = None
    rag_chunk_tokens: int = 500
    rag_chunk_overlap_tokens: int = 100
    rag_candidates: int = 24
    rag_final_passages: int = 6
    rag_min_rerank_score: float = -6.0
    rag_rrf_k: int = 60
    knowledge_allow_source_verified: bool = True
    knowledge_base_dir: Path = REPO_ROOT / "knowledge_base"
    knowledge_fetch_user_agent: str = "HealthLensAI-KnowledgeIngestion/0.1 (research prototype)"

    # ---- Clinical safety -------------------------------------------------------------------
    clinical_rules_file: str = "clinical_rules/demo_rules_v1.yaml"
    analyte_catalog_file: str = "clinical_rules/analyte_catalog.yaml"
    recent_report_days: int = 7
    stale_report_days: int = 90

    # ---- Healthcare discovery --------------------------------------------------------------
    google_maps_api_key: SecretStr | None = None
    places_search_radius_m: int = 10_000
    emergency_number: str = "112"

    # ---- Rate limiting ---------------------------------------------------------------------
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 10
    rate_limit_upload_per_hour: int = 30
    rate_limit_default_per_minute: int = 120
    rate_limit_care_per_minute: int = 10

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, value: str) -> str:
        return ",".join(o.strip() for o in value.split(",") if o.strip())

    @model_validator(mode="after")
    def _validate_consistency(self) -> Settings:
        problems: list[str] = []
        if self.auth_provider == "supabase":
            if not self.supabase_url or not self.supabase_anon_key:
                problems.append("AUTH_PROVIDER=supabase requires SUPABASE_URL and SUPABASE_ANON_KEY")
        if self.storage_backend == "supabase":
            if not self.supabase_url or not self.supabase_service_role_key:
                problems.append("STORAGE_BACKEND=supabase requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        if self.orchestrator == "n8n":
            if not self.n8n_webhook_url or not self.internal_webhook_secret:
                problems.append("ORCHESTRATOR=n8n requires N8N_WEBHOOK_URL and INTERNAL_WEBHOOK_SECRET")
        if self.ai_provider in ("anthropic", "gemini") and not self.ai_api_key:
            problems.append(f"AI_PROVIDER={self.ai_provider} requires AI_API_KEY")
        if self.ai_provider == "gemini" and not self.ai_model.startswith("gemini"):
            problems.append("AI_PROVIDER=gemini requires AI_MODEL to be a Gemini model (e.g. gemini-2.5-flash)")
        if self.app_env == AppEnv.production:
            if self.demo_mode:
                problems.append("DEMO_MODE must be false in production")
            if self.ai_provider == "extractive":
                problems.append("Production requires a configured LLM provider (AI_PROVIDER)")
            if self.auth_provider == "local" and self.local_jwt_secret.get_secret_value().startswith("dev-only"):
                problems.append("LOCAL_JWT_SECRET must be set to a strong secret in production")
            if self.storage_backend == "local" and not self.storage_encryption_key:
                problems.append("STORAGE_ENCRYPTION_KEY is required for local storage in production")
            if not self.cookie_secure:
                problems.append("COOKIE_SECURE must be true in production (HTTPS)")
            if self.embedding_backend == "hashing":
                problems.append("EMBEDDING_BACKEND=hashing is a test-only backend")
        if problems:
            raise ConfigurationError("; ".join(problems))
        return self

    # ---- Helpers ---------------------------------------------------------------------------
    @property
    def is_production(self) -> bool:
        return self.app_env == AppEnv.production

    @property
    def cors_origin_list(self) -> list[str]:
        return [o for o in self.cors_origins.split(",") if o]

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url.get_secret_value()
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    def kb_path(self, relative: str) -> Path:
        return self.knowledge_base_dir / relative

    def public_config(self) -> dict[str, object]:
        """Browser-safe configuration. Never include secrets here."""
        return {
            "app_name": self.app_name,
            "demo_mode": self.demo_mode,
            "auth_provider": self.auth_provider,
            "google_oauth_enabled": self.google_oauth_enabled and self.auth_provider == "supabase",
            "max_upload_bytes": self.max_upload_bytes,
            "max_pdf_pages": self.max_pdf_pages,
            "accepted_mime_types": ["application/pdf", "image/jpeg", "image/png"],
            "facility_search_configured": self.google_maps_api_key is not None,
            "ai_provider": self.ai_provider,
            "clinical_rules_mode": "synthetic_demonstration",
            "emergency_number": self.emergency_number,
            "languages": ["en", "hi"],
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # The test suite must never pick up a developer's .env (real keys, demo-mode switches).
    if os.environ.get("APP_ENV") == "test":
        return Settings(_env_file=None)
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
