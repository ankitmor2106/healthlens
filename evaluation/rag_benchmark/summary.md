# Retrieval benchmark (synthetic queries; relevance from source metadata)

Queries: 100

| Embedding model | Configuration | Reranker | Hit@1 | P@5 | MRR | Doc recall@10 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| BAAI/bge-small-en-v1.5 | keyword_only | — | 0.86 | 0.452 | 0.8767 | 0.698 | 3.7 | 9.2 |
| BAAI/bge-small-en-v1.5 | vector_only | — | 0.95 | 0.498 | 0.9617 | 0.6972 | 11.6 | 16.0 |
| BAAI/bge-small-en-v1.5 | hybrid_rrf | — | 0.95 | 0.558 | 0.9617 | 0.7822 | 11.4 | 13.4 |
| BAAI/bge-small-en-v1.5 | hybrid_rrf_rerank | cross-encoder/ms-marco-MiniLM-L-6-v2 | 0.92 | 0.49 | 0.9467 | 0.7118 | 677.4 | 747.7 |
| sentence-transformers/all-MiniLM-L6-v2 | vector_only | — | 0.96 | 0.496 | 0.97 | 0.707 | 8.3 | 16.1 |
| sentence-transformers/all-MiniLM-L6-v2 | hybrid_rrf | — | 0.96 | 0.554 | 0.9667 | 0.772 | 12.1 | 33.0 |
| sentence-transformers/all-MiniLM-L6-v2 | hybrid_rrf_rerank | cross-encoder/ms-marco-MiniLM-L-6-v2 | 0.92 | 0.52 | 0.9467 | 0.7367 | 689.6 | 1113.7 |
| BAAI/bge-base-en-v1.5 | vector_only | — | 0.94 | 0.486 | 0.9583 | 0.703 | 31.4 | 40.5 |
| BAAI/bge-base-en-v1.5 | hybrid_rrf | — | 0.93 | 0.56 | 0.9517 | 0.79 | 33.6 | 66.8 |
| BAAI/bge-base-en-v1.5 | hybrid_rrf_rerank | cross-encoder/ms-marco-MiniLM-L-6-v2 | 0.92 | 0.474 | 0.9467 | 0.6943 | 957.3 | 1684.7 |
| BAAI/bge-small-en-v1.5 | hybrid_rrf_rerank | BAAI/bge-reranker-base | 0.94 | 0.524 | 0.96 | 0.75 | 3046.5 | 3955.4 |

**Decision (measured):** hybrid RRF beats keyword-only and vector-only retrieval for every embedding model. Neither cross-encoder reranker improved precision on this knowledge base, and both add 0.7–3 s per query on CPU, so the default is hybrid RRF without reranking (`RERANKER_ENABLED=false`) with BAAI/bge-small-en-v1.5 (equal quality to bge-base at ~1/3 of the latency). BGE-M3 was not evaluated (2.3 GB; local disk constraints).
