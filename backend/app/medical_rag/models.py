"""Embedding and reranking models (replaceable, cached, CPU-friendly)."""

from __future__ import annotations

import hashlib
import itertools
import re
import threading
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    model_name: str
    model_version: str
    dimensions: int

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer
        from sentence_transformers import __version__ as st_version

        settings = get_settings()
        self.model_name = model_name
        self._model = SentenceTransformer(
            model_name, device="cpu", cache_folder=str(settings.hf_cache_dir) if settings.hf_cache_dir else None
        )
        dim_fn = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dimensions = int(dim_fn() or 0)
        self.model_version = f"st-{st_version}"
        name = model_name.lower()
        self._query_prefix = BGE_QUERY_INSTRUCTION if ("bge-" in name and "-en" in name) else ""
        self._lock = threading.Lock()

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            return np.asarray(self._model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False))

    def embed_query(self, text: str) -> np.ndarray:
        with self._lock:
            return np.asarray(self._model.encode([self._query_prefix + text], normalize_embeddings=True, show_progress_bar=False)[0])


class HashingEmbedder:
    """Deterministic feature-hashing embedder for tests/CI only (not semantic)."""

    def __init__(self, dimensions: int = 384) -> None:
        self.model_name = f"hashing-{dimensions}"
        self.model_version = "1"
        self.dimensions = dimensions

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dimensions, dtype=np.float32)
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        for tok in tokens + [f"{a}_{b}" for a, b in itertools.pairwise(tokens)]:
            h = int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest()[:8], 16)
            v[h % self.dimensions] += 1.0 if (h >> 31) & 1 else -1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dimensions))

    def embed_query(self, text: str) -> np.ndarray:
        return self._vec(text)


class Reranker(Protocol):
    model_name: str

    def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import CrossEncoder

        settings = get_settings()
        self.model_name = model_name
        self._model = CrossEncoder(
            model_name,
            device="cpu",
            max_length=512,
            cache_folder=str(settings.hf_cache_dir) if settings.hf_cache_dir else None,
        )
        self._lock = threading.Lock()

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        with self._lock:
            scores = self._model.predict([(query, p) for p in passages], batch_size=16, show_progress_bar=False)
        return [float(s) for s in np.asarray(scores).reshape(-1)]


@lru_cache(maxsize=4)
def get_embedder(model_name: str | None = None) -> Embedder:
    settings = get_settings()
    name = model_name or settings.embedding_model
    if settings.embedding_backend == "hashing" or name.startswith("hashing-"):
        dims = int(name.split("-")[1]) if name.startswith("hashing-") else 384
        return HashingEmbedder(dims)
    return SentenceTransformerEmbedder(name)


@lru_cache(maxsize=4)
def get_reranker(model_name: str | None = None) -> Reranker | None:
    settings = get_settings()
    if not settings.reranker_enabled:
        return None
    try:
        return CrossEncoderReranker(model_name or settings.reranker_model)
    except Exception as exc:  # noqa: BLE001 - reranker is optional; retrieval degrades to fused order
        log.warning("reranker unavailable", fields={"error": type(exc).__name__})
        return None
