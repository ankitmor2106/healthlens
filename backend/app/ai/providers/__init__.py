"""Provider factory."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings


class ExtractiveProvider:
    name = "extractive"
    model = "evidence-extractive-composer"
    generation_mode = "extractive"

    def generate_json(self, **_: Any) -> Any:  # pragma: no cover - never called for extractive mode
        raise NotImplementedError


def get_provider() -> Any:
    settings = get_settings()
    if settings.ai_provider == "gemini":
        from app.ai.providers.gemini_provider import GeminiProvider

        return GeminiProvider()
    if settings.ai_provider == "anthropic":
        from app.ai.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider()
    return ExtractiveProvider()
