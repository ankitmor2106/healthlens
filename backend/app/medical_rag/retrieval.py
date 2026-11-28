"""Hybrid medical retrieval: pgvector semantic search + PostgreSQL full-text search, fused
with Reciprocal Rank Fusion, filtered for applicability and reranked with a cross-encoder.

Similarity and rerank scores are relevance signals only — they are never presented or used
as medical confidence.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.medical_rag.models import Embedder, Reranker, get_embedder, get_reranker
from app.medical_rag.store import knowledge_version

log = get_logger(__name__)


@dataclass(slots=True)
class RetrievalQuery:
    id: str
    text: str
    terms: list[str]
    target_tests: list[str]
    purpose: str  # explain_abnormal | explain_test | pattern | education
    finding_refs: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Passage:
    chunk_id: str
    document_id: str
    title: str
    heading: str | None
    content: str
    url: str
    source_id: str
    organization: str
    review_status: str
    evidence_category: str
    authority_tier: int
    associated_tests: list[str]
    last_reviewed_date: str | None
    vector_rank: int | None = None
    keyword_rank: int | None = None
    fused_score: float = 0.0
    rerank_score: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__slots__}  # type: ignore[attr-defined]


@dataclass(slots=True)
class RetrievalResult:
    query: RetrievalQuery
    passages: list[Passage]
    status: str  # ok | insufficient_evidence
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class RetrievalConfig:
    use_vector: bool = True
    use_keyword: bool = True
    use_rerank: bool = True
    candidates: int = 24
    final: int = 6
    population: str = "general_adult"
    jurisdictions: tuple[str, ...] = ("global", "IN")
    max_per_document: int = 2


_cache: OrderedDict[tuple[Any, ...], RetrievalResult] = OrderedDict()
_cache_lock = threading.Lock()
_CACHE_SIZE = 512


def _allowed_statuses() -> list[str]:
    settings = get_settings()
    return ["clinician_approved"] + (["source_verified"] if settings.knowledge_allow_source_verified else [])


def _tsquery(terms: list[str], fallback: str) -> str:
    parts = []
    for t in terms or [fallback]:
        t = re.sub(r'["\\]', " ", t).strip()
        if t:
            parts.append(f'"{t}"' if " " in t else t)
    return " OR ".join(parts) if parts else fallback


_FILTER_SQL = """
  d.status = 'active'
  and d.review_status = any(:allowed)
  and d.jurisdiction = any(:juris)
  and (d.population in ('general_adult', 'general', 'all') or d.population = :population)
"""


def _vector_search(session: Session, embedder: Embedder, query: str, k: int, cfg: RetrievalConfig) -> list[tuple[str, float]]:
    vec = embedder.embed_query(query).tolist()
    dims = int(embedder.dimensions)
    sql = text(f"""
        select c.id::text, 1 - (e.embedding::vector({dims}) <=> cast(:q as vector({dims}))) as sim
        from medical_embeddings e
        join medical_document_chunks c on c.id = e.chunk_id
        join medical_documents d on d.id = c.document_id
        where e.model_name = :model and {_FILTER_SQL}
        order by e.embedding::vector({dims}) <=> cast(:q as vector({dims}))
        limit :k
    """)
    rows = session.execute(
        sql,
        {
            "q": str(vec),
            "model": embedder.model_name,
            "k": k,
            "allowed": _allowed_statuses(),
            "juris": list(cfg.jurisdictions),
            "population": cfg.population,
        },
    ).all()
    return [(r[0], float(r[1])) for r in rows]


def _keyword_search(session: Session, q: RetrievalQuery, k: int, cfg: RetrievalConfig) -> list[tuple[str, float]]:
    sql = text(f"""
        select c.id::text, ts_rank_cd(c.fts, query, 32) as rank
        from medical_document_chunks c
        join medical_documents d on d.id = c.document_id,
             websearch_to_tsquery('english', :tsq) query
        where c.fts @@ query and {_FILTER_SQL}
        order by rank desc, (c.associated_tests && cast(:tests as text[])) desc
        limit :k
    """)
    rows = session.execute(
        sql,
        {
            "tsq": _tsquery(q.terms, q.text),
            "k": k,
            "tests": q.target_tests,
            "allowed": _allowed_statuses(),
            "juris": list(cfg.jurisdictions),
            "population": cfg.population,
        },
    ).all()
    return [(r[0], float(r[1])) for r in rows]


def _load_passages(session: Session, ids: list[str]) -> dict[str, Passage]:
    if not ids:
        return {}
    sql = text("""
        select c.id::text, d.id::text, d.title, c.section_heading, c.content, d.source_url, d.source_id,
               s.organization, d.review_status, d.evidence_category, d.authority_tier, c.associated_tests,
               d.last_reviewed_date
        from medical_document_chunks c
        join medical_documents d on d.id = c.document_id
        join medical_sources s on s.id = d.source_id
        where c.id in :ids
    """).bindparams(bindparam("ids", expanding=True))
    out = {}
    for r in session.execute(sql, {"ids": [uuid.UUID(i) for i in ids]}).all():
        out[r[0]] = Passage(
            chunk_id=r[0],
            document_id=r[1],
            title=r[2],
            heading=r[3],
            content=r[4],
            url=r[5],
            source_id=r[6],
            organization=r[7],
            review_status=r[8],
            evidence_category=r[9],
            authority_tier=int(r[10]),
            associated_tests=list(r[11] or []),
            last_reviewed_date=r[12].isoformat() if r[12] else None,
        )
    return out


def rrf_fuse(rankings: list[list[str]], k: int) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return scores


def _mentions_target(p: Passage, q: RetrievalQuery) -> bool:
    if not q.target_tests:
        return True
    if set(p.associated_tests) & set(q.target_tests):
        return True
    blob = f"{p.title} {p.heading or ''} {p.content}".lower()
    return any(t.lower() in blob for t in q.terms if len(t) >= 3)


def retrieve(
    session: Session,
    q: RetrievalQuery,
    cfg: RetrievalConfig | None = None,
    *,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    kb_version: str | None = None,
) -> RetrievalResult:
    settings = get_settings()
    cfg = cfg or RetrievalConfig(candidates=settings.rag_candidates, final=settings.rag_final_passages)
    embedder = embedder or (get_embedder() if cfg.use_vector else None)
    if cfg.use_rerank and reranker is None:
        reranker = get_reranker()
    kb_version = kb_version or knowledge_version(session)
    key = (
        q.text,
        tuple(q.terms),
        tuple(q.target_tests),
        cfg.use_vector,
        cfg.use_keyword,
        cfg.use_rerank,
        cfg.candidates,
        cfg.final,
        cfg.population,
        cfg.jurisdictions,
        kb_version,
        getattr(embedder, "model_name", None),
        getattr(reranker, "model_name", None),
    )
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]

    timings: dict[str, float] = {}
    rankings: list[list[str]] = []
    vec_ranks: dict[str, int] = {}
    kw_ranks: dict[str, int] = {}
    if cfg.use_vector and embedder is not None:
        t0 = time.perf_counter()
        vec = _vector_search(session, embedder, q.text, cfg.candidates, cfg)
        timings["vector_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        rankings.append([cid for cid, _ in vec])
        vec_ranks = {cid: i for i, (cid, _) in enumerate(vec, 1)}
    if cfg.use_keyword:
        t0 = time.perf_counter()
        kw = _keyword_search(session, q, cfg.candidates, cfg)
        timings["keyword_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        rankings.append([cid for cid, _ in kw])
        kw_ranks = {cid: i for i, (cid, _) in enumerate(kw, 1)}
    fused = rrf_fuse(rankings, settings.rag_rrf_k)
    candidate_ids = [cid for cid, _ in sorted(fused.items(), key=lambda x: -x[1])][: cfg.candidates]
    passages = _load_passages(session, candidate_ids)
    ordered = [passages[c] for c in candidate_ids if c in passages]
    for p in ordered:
        p.fused_score = round(fused[p.chunk_id], 5)
        p.vector_rank = vec_ranks.get(p.chunk_id)
        p.keyword_rank = kw_ranks.get(p.chunk_id)

    if cfg.use_rerank and reranker is not None and ordered:
        t0 = time.perf_counter()
        scores = reranker.score(q.text, [f"{p.title}. {p.heading or ''}. {p.content}" for p in ordered])
        timings["rerank_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        for p, s in zip(ordered, scores, strict=True):
            p.rerank_score = round(s, 4)
        # Relevance first; authority tier (lower = stronger evidence) breaks near-ties.
        ordered.sort(key=lambda p: (-(p.rerank_score or 0.0), p.authority_tier))
        ordered = [p for p in ordered if (p.rerank_score or 0.0) >= settings.rag_min_rerank_score]

    final: list[Passage] = []
    per_doc: dict[str, int] = {}
    for p in ordered:
        if per_doc.get(p.document_id, 0) >= cfg.max_per_document:
            continue
        final.append(p)
        per_doc[p.document_id] = per_doc.get(p.document_id, 0) + 1
        if len(final) >= cfg.final:
            break
    relevant = [p for p in final if _mentions_target(p, q)]
    status = "ok" if relevant else "insufficient_evidence"
    result = RetrievalResult(query=q, passages=relevant if relevant else [], status=status, timings_ms=timings)
    with _cache_lock:
        _cache[key] = result
        if len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return result


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
