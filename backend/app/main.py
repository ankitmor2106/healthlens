"""HealthLens AI API entry point."""

from __future__ import annotations

import json
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import admin, auth, care, internal, jobs, misc, profile, reports
from app.core.config import AppEnv, get_settings
from app.core.db import check_database
from app.core.errors import AppError, error_body
from app.core.logging import configure_logging, get_logger
from app.middleware.http import (
    BodySizeLimitMiddleware,
    CorrelationIdMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)

log = get_logger("app")
_state: dict[str, Any] = {"models_warm": False, "worker_stop": None}


def _warm_models() -> None:
    try:
        from app.medical_rag.models import get_embedder, get_reranker

        get_embedder()
        get_reranker()
        _state["models_warm"] = True
    except Exception as exc:  # noqa: BLE001
        log.warning("model warm-up failed", fields={"error": type(exc).__name__})


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()  # raises ConfigurationError on invalid configuration
    configure_logging(settings.log_level)
    try:
        from app.services.rules_sync import sync_rules

        changed = sync_rules()
        log.info("clinical rules synchronised", fields={"count": changed})
    except Exception as exc:  # noqa: BLE001 - readiness will report the problem
        log.error("rule sync failed", fields={"error": type(exc).__name__})
    if settings.app_env != AppEnv.test:
        threading.Thread(target=_warm_models, name="model-warmup", daemon=True).start()
    if settings.embedded_worker and settings.orchestrator == "worker" and settings.app_env != AppEnv.test:
        from app.services.jobs import start_embedded_worker

        _state["worker_stop"] = start_embedded_worker()
    log.info(
        "api started",
        fields={
            "env": settings.app_env.value,
            "demo_mode": settings.demo_mode,
            "auth": settings.auth_provider,
            "storage": settings.storage_backend,
            "ai": settings.ai_provider,
            "orchestrator": settings.orchestrator,
        },
    )
    yield
    if _state["worker_stop"] is not None:
        _state["worker_stop"].set()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="HealthLens AI API",
        version="0.1.0",
        description=(
            "Evidence-grounded medical report explanation API (research prototype — not a medical device). "
            "All user endpoints require authentication; internal endpoints require the internal service secret."
        ),
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json",
    )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Correlation-ID", "Authorization"],
        max_age=600,
    )
    app.add_middleware(CorrelationIdMiddleware)

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError) -> JSONResponse:
        cid = getattr(request.state, "correlation_id", None)
        return JSONResponse(error_body(exc.code, exc.message, cid, **exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        cid = getattr(request.state, "correlation_id", None)
        fields = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg", "invalid")} for e in exc.errors()]
        return JSONResponse(
            error_body("validation_failed", "Some information is missing or invalid.", cid, fields=fields[:20]), status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        cid = getattr(request.state, "correlation_id", None)
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse(
            error_body(code, "The requested resource was not found." if exc.status_code == 404 else "Request failed.", cid),
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        cid = getattr(request.state, "correlation_id", None)
        log.error("unhandled error", exc_info=exc)
        return JSONResponse(error_body("internal_error", "Something went wrong. Please try again.", cid), status_code=500)

    for module in (auth, profile, reports, jobs, misc, care, internal, admin):
        app.include_router(module.router)

    if settings.app_env in (AppEnv.development, AppEnv.test):
        from app.api.v1 import dev

        app.include_router(dev.router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    def ready() -> JSONResponse:
        checks: dict[str, Any] = {}
        ok = True
        try:
            check_database()
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001
            checks["database"] = "unavailable"
            ok = False
        try:
            from sqlalchemy import func, select

            from app.core.db import service_session
            from app.models.tables import MedicalDocument

            with service_session() as s:
                n = s.execute(select(func.count()).where(MedicalDocument.status == "active")).scalar_one()
            checks["knowledge_base"] = f"{n} active documents" if n else "empty"
        except Exception:  # noqa: BLE001
            checks["knowledge_base"] = "unavailable"
        checks["models"] = "warm" if _state["models_warm"] else "loading"
        checks["ai_provider"] = settings.ai_provider + (
            " (configured)" if settings.ai_provider == "extractive" or settings.ai_api_key else " (missing key)"
        )
        checks["facility_search"] = "configured" if settings.google_maps_api_key else "not_configured"
        checks["orchestrator"] = settings.orchestrator
        checks["demo_mode"] = settings.demo_mode
        return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503)

    return app


app = create_app()


def export_openapi(path: str) -> None:
    with open(path, "w") as f:
        json.dump(app.openapi(), f, indent=2)
