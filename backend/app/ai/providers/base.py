"""LLM provider interface. Providers are replaceable; the rest of the pipeline only depends on
this contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(slots=True)
class GenerationResult:
    text: str
    provider: str
    model: str
    request_id: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    served_by_fallback: bool = False


class LLMProvider(Protocol):
    name: str
    model: str
    generation_mode: str  # llm | extractive

    def generate_json(self, *, system: str, user: str, schema: dict[str, Any]) -> GenerationResult: ...
