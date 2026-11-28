"""Claude (Anthropic API) provider using structured JSON outputs.

Only de-identified, structured findings and public evidence passages are sent — never the
uploaded document, OCR text, names or contact details.
"""

from __future__ import annotations

from typing import Any

import anthropic

from app.ai.providers.base import GenerationResult
from app.core.config import get_settings
from app.core.errors import PermanentProcessingError, TransientProcessingError
from app.core.logging import get_logger

log = get_logger(__name__)


class AnthropicProvider:
    name = "anthropic"
    generation_mode = "llm"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.ai_api_key:
            raise PermanentProcessingError("ai_not_configured", "The AI service is not configured.")
        self.model = settings.ai_model
        self.effort = settings.ai_effort
        self.client = anthropic.Anthropic(
            api_key=settings.ai_api_key.get_secret_value(),
            timeout=settings.ai_timeout_seconds,
            max_retries=2,
        )

    def generate_json(self, *, system: str, user: str, schema: dict[str, Any]) -> GenerationResult:
        try:
            # Server-side refusal fallback ("default" routes by refusal category) keeps a
            # policy decline on one model from failing the analysis outright.
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"format": {"type": "json_schema", "schema": schema}, "effort": self.effort},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError as exc:
            raise TransientProcessingError("ai_rate_limited") from exc
        except anthropic.APIConnectionError as exc:
            raise TransientProcessingError("ai_unreachable") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500 or exc.status_code in (408, 409):
                raise TransientProcessingError("ai_server_error") from exc
            log.error("ai request rejected", fields={"status": exc.status_code})
            raise PermanentProcessingError("ai_request_rejected", "The AI service rejected the request.") from exc

        if response.stop_reason == "refusal":
            raise PermanentProcessingError("ai_refused", "The AI service declined to produce an explanation.")
        if response.stop_reason == "max_tokens":
            raise TransientProcessingError("ai_output_truncated")
        text = next((b.text for b in response.content if getattr(b, "type", None) == "text"), "")
        served_by_fallback = any(
            getattr(entry, "type", None) == "fallback_message" for entry in (getattr(response.usage, "iterations", None) or [])
        )
        usage = {
            "input_tokens": getattr(response.usage, "input_tokens", None),
            "output_tokens": getattr(response.usage, "output_tokens", None),
        }
        return GenerationResult(
            text=text,
            provider=self.name,
            model=response.model,
            request_id=getattr(response, "_request_id", None),
            usage=usage,
            served_by_fallback=served_by_fallback,
        )
