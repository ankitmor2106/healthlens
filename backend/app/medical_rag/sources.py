"""Approved source registry (knowledge_base/source_registry/sources.yaml)."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import yaml

from app.core.config import get_settings


@dataclass(frozen=True, slots=True)
class SourceSpec:
    id: str
    name: str
    organization: str
    base_url: str | None
    source_type: str
    license: str
    reuse_terms: str
    authority_tier: int
    evidence_category: str
    jurisdiction: str
    population: str
    enabled: bool
    config: dict[str, Any] = field(default_factory=dict)
    blocked_reason: str | None = None


@dataclass(frozen=True, slots=True)
class Registry:
    version: str
    sources: dict[str, SourceSpec]

    def enabled(self) -> list[SourceSpec]:
        return [s for s in self.sources.values() if s.enabled]


@lru_cache(maxsize=1)
def load_registry() -> Registry:
    path = get_settings().kb_path("source_registry/sources.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources: dict[str, SourceSpec] = {}
    for item in data["sources"]:
        for required in ("license", "reuse_terms", "authority_tier", "evidence_category"):
            if not item.get(required):
                raise ValueError(f"source {item.get('id')} is missing {required}")
        spec = SourceSpec(
            id=item["id"],
            name=item["name"],
            organization=item["organization"],
            base_url=item.get("base_url"),
            source_type=item["source_type"],
            license=item["license"],
            reuse_terms=" ".join(str(item["reuse_terms"]).split()),
            authority_tier=int(item["authority_tier"]),
            evidence_category=item["evidence_category"],
            jurisdiction=item.get("jurisdiction", "global"),
            population=item.get("population", "general_adult"),
            enabled=bool(item.get("enabled", False)),
            config=item.get("config") or {},
            blocked_reason=item.get("blocked_reason"),
        )
        sources[spec.id] = spec
    return Registry(version=str(data["registry_version"]), sources=sources)
