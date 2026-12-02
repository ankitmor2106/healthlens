"""Google Gemini provider (Google Gen AI SDK) using JSON-mode structured output.

Only de-identified, structured findings and public evidence passages are sent — never the
uploaded document, OCR text, names or contact details. Note: on the Gemini API free tier,
Google may use prompts to improve its products; use a billing-enabled (paid tier) project for
anything beyond synthetic data.
"""

from __future__ import annotations

import json
from typing import Any

from google import genai
from google.genai import errors, types

from app.ai.providers.base import GenerationResult
from app.core.config import get_settings
from app.core.errors import PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger

log = get_logger(__name__)


THINKING_LEVELS = {
    "low": types.ThinkingLevel.LOW,
    "medium": types.ThinkingLevel.MEDIUM,
    "high": types.ThinkingLevel.HIGH,
    "xhigh": types.ThinkingLevel.XHIGH,
    "max": types.ThinkingLevel.XHIGH,
}


class GeminiProvider:
    name = "gemini"
    generation_mode = "llm"

    def __init__(self, client: Any | None = None) -> None:
        settings = get_settings()
        if not settings.ai_api_key and client is None:
            raise PermanentProcessingError("ai_not_configured", "The AI service is not configured.")
        self.model = settings.ai_model
        timeout_ms = int(settings.ai_timeout_seconds * 1000)
        self.client = client or genai.Client(
            api_key=settings.ai_api_key.get_secret_value(),  # type: ignore[union-attr]
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self._schema_supported = True
        self._thinking_supported = True

    def _thinking(self) -> types.ThinkingConfig | None:
        # AI_EFFORT controls how long the model "thinks" before answering; Gemini's default is slow.
        level = THINKING_LEVELS.get(get_settings().ai_effort)
        return types.ThinkingConfig(thinking_level=level) if self._thinking_supported and level else None

    def _config(self, system: str, schema: dict[str, Any]) -> types.GenerateContentConfig:
        if self._schema_supported:
            return types.GenerateContentConfig(
                system_instruction=system, response_mime_type="application/json", response_json_schema=schema,
                temperature=0.2, thinking_config=self._thinking(),
            )
        # Fallback when the API rejects the schema: JSON mode with the schema spelled out in the prompt;
        # the output is still validated against the Pydantic model by the interpreter.
        return types.GenerateContentConfig(
            system_instruction=f"{system}\n\nThe JSON object must conform to this JSON Schema:\n{json.dumps(schema)}",
            response_mime_type="application/json", temperature=0.2, thinking_config=self._thinking(),
        )

    def _call(self, model: str, system: str, user: str, schema: dict[str, Any]) -> Any:
        for _ in range(2):
            try:
                return self.client.models.generate_content(model=model, contents=user, config=self._config(system, schema))
            except errors.ClientError as exc:
                code = getattr(exc, "code", None)
                message = str(getattr(exc, "message", "") or exc).lower()
                if code == 400 and self._thinking_supported and "thinking" in message:
                    log.warning("gemini model does not accept a thinking level; retrying without it")
                    self._thinking_supported = False
                    continue
                if code == 400 and self._schema_supported and "schema" in message:
                    log.warning("gemini rejected response schema; retrying in JSON mode")
                    self._schema_supported = False
                    continue
                raise
        raise PermanentProcessingError("ai_request_rejected", "The AI service rejected the request.")

    def generate_json(self, *, system: str, user: str, schema: dict[str, Any]) -> GenerationResult:
        models = [self.model, *[m.strip() for m in get_settings().ai_fallback_models.split(",") if m.strip()]]
        response = None
        last_transient: str | None = None
        for i, model in enumerate(models):
            try:
                response = self._call(model, system, user, schema)
                break
            except errors.ClientError as exc:
                code = getattr(exc, "code", None)
                if code == 429:
                    last_transient = "ai_rate_limited"
                elif code == 404:
                    if i + 1 < len(models):
                        log.warning("gemini model unavailable; trying fallback", fields={"model": model})
                        continue
                    raise PermanentProcessingError(
                        "ai_model_unavailable", "The configured AI model is not available. Check AI_MODEL."
                    ) from exc
                else:
                    log.error("ai request rejected", fields={"status": code})
                    raise PermanentProcessingError("ai_request_rejected", "The AI service rejected the request.") from exc
            except (errors.ServerError, errors.APIError):
                last_transient = "ai_server_error"
            except (OSError, TimeoutError):
                last_transient = "ai_unreachable"
            # Overloaded / rate-limited / unreachable: try the next configured model.
            if i + 1 < len(models):
                log.warning("gemini model busy; trying fallback", fields={"model": model, "next": models[i + 1]})
        if response is None:
            raise TransientProcessingError(last_transient or "ai_server_error")

        candidates = getattr(response, "candidates", None) or []
        finish = str(getattr(candidates[0], "finish_reason", "") or "") if candidates else ""
        if not candidates or "SAFETY" in finish or "PROHIBITED" in finish or "BLOCKLIST" in finish:
            raise PermanentProcessingError("ai_refused", "The AI service declined to produce an explanation.")
        if "MAX_TOKENS" in finish:
            raise TransientProcessingError("ai_output_truncated")
        text = getattr(response, "text", None) or ""
        meta = getattr(response, "usage_metadata", None)
        usage = {
            "input_tokens": getattr(meta, "prompt_token_count", None),
            "output_tokens": getattr(meta, "candidates_token_count", None),
        }
        return GenerationResult(text=text, provider=self.name, model=getattr(response, "model_version", None) or self.model,
                                usage=usage)


def list_models() -> list[str]:
    """Models available to the configured key that support content generation."""
    settings = get_settings()
    client = genai.Client(api_key=settings.ai_api_key.get_secret_value())  # type: ignore[union-attr]
    names = []
    for m in client.models.list():
        actions = getattr(m, "supported_actions", None) or []
        if not actions or "generateContent" in actions:
            names.append(str(m.name).removeprefix("models/"))
    return sorted(names)
