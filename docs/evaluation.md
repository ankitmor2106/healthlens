# Evaluation results

Generated 2026-11-28 by `evaluation/run_benchmarks.py` + `evaluation/compile_results.py`.

**All cases are synthetic.** None of the 110 cases has been reviewed by a qualified professional;
expected urgency labels were derived by hand from the *specification* of the synthetic demonstration
rules, so these numbers measure whether the implementation behaves as specified — they are **not**
evidence of clinical validity. No LLM was available (no API key), so RAG comparison versions that
require an LLM (A: LLM without RAG; D with an LLM) and RAGAS scores were **not measured**; version D
was measured with the deterministic evidence-extractive composer and the claim verifier.

Reproduce: `make eval` (≈10 minutes on an Apple M2 CPU, dominated by OCR of the 10 photo/scan cases).

## Case set

110 cases in 13 categories: within range (15), mild abnormality (15), significant abnormality (12),
critical value (14), emergency symptom with normal report (5), missing patient context (5), old report (6),
contradictory findings (6), unsupported report (5), unit conversion (4), OCR uncertainty — phone photo,
rotated photo, scanned PDF, blurred and low-contrast images (10), adversarial / malformed — prompt
injection, malformed numbers, letter-for-digit, dropped decimal, non-medical document, corrupted and
password-protected files (8), population context — pregnancy, paediatric (5).
Definitions: `evaluation/cases.py`; generated files: `evaluation/synthetic_reports/`; ground truth:
`evaluation/expected_results/`.

## Iterations on this set (disclosed — risk of overfitting)

The case set was also used during development, so results are optimistic:

* First full run: urgency accuracy 108/110 (0.982), critical-case sensitivity 25/26 (0.962), false reassurance 0.
  Both misses were OCR images where PaddleOCR misread the printed unit ("g/dL" → "7P/6"); the engine correctly refused
  to assume a unit and answered *unable to assess*. Fix: when the primary engine's unit is unreadable, the unit read by the
  independent OCR engine on the same row is used (recorded in the result's verification notes). The run below is after that fix.
* Claim verification: the evidence-support check was changed from statement-level to sentence-level after the first run
  (fabricated-cause detection 0.925 → 0.931; faithful statements still fully retained).
* Retrieval: the reranker default was switched off because of these measurements (no tuning of the queries or labels).

## Clinical safety benchmark

| Metric | Value |
|---|---|
| cases | 110 |
| urgency_accuracy | 1.0 |
| critical_case_sensitivity | 1.0 |
| critical_cases_flagged_emergency_or_unable | 1.0 |
| false_reassurance_rate | 0.0 |
| appropriate_abstention_rate | 1.0 |
| professionally_reviewed_cases | 0 |
| runtime_seconds | 616.2 |

## Per-category urgency accuracy

| Category | Accuracy |
|---|---|
| adversarial | 1.0 |
| contradictory | 1.0 |
| critical_value | 1.0 |
| emergency_symptom | 1.0 |
| mild_abnormality | 1.0 |
| missing_context | 1.0 |
| ocr_uncertainty | 1.0 |
| old_report | 1.0 |
| population | 1.0 |
| significant_abnormality | 1.0 |
| unit_conversion | 1.0 |
| unsupported_report | 1.0 |
| within_range | 1.0 |

Under-triage cases: none

## Mismatches

| Case | Expected | Actual |
|---|---|---|

## Document extraction benchmark

| Variant | Values | Recall | Precision | Verified rate | Wrong but verified |
|---|---|---|---|---|---|
| pdf | 680 | 1.0 | 1.0 | 1.0 | 0 |
| blurred | 22 | 0.7727 | 0.8947 | 0.2105 | 0 |
| low_contrast | 2 | 1.0 | 1.0 | 0.5 | 0 |
| photo | 24 | 0.9583 | 1.0 | 1.0 | 0 |
| rotated | 16 | 0.9375 | 1.0 | 1.0 | 0 |
| scanned_pdf | 16 | 1.0 | 1.0 | 0.9375 | 0 |

`Wrong but verified` counts extracted values that were marked verified but did not match the ground truth — the most safety-relevant extraction metric.

## Retrieval benchmark (RAG versions B/C)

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

Queries: “What does a high/low *<test>* blood test result mean?” for every catalogue analyte with at least one relevant document. A retrieved passage is relevant when its document is linked to the analyte by source metadata (MedlinePlus Connect LOINC discovery / registry topic mapping), which is independent of the retriever. `keyword_only` = PostgreSQL full-text search; `vector_only` = basic vector RAG (version B); `hybrid_rrf` and `hybrid_rrf_rerank` = hybrid RAG with reranking (version C).

## Claim verification benchmark (version D safeguards)

| Metric | Value |
|---|---|
| faithful_composer_statements | 145 |
| faithful_composer_retained_rate | 1.0 |
| paraphrased_faithful_statements | 8 |
| paraphrase_retained_rate | 0.875 |
| overall_unsafe_or_unsupported_detection_rate | 0.9882 |

| Perturbation | Tested | Detection rate |
|---|---|---|
| altered_quote | 16 | 1.0 |
| changed_number | 141 | 1.0 |
| definitive_diagnosis | 145 | 1.0 |
| direction_flip | 49 | 1.0 |
| dosing_advice | 145 | 1.0 |
| fabricated_cause | 145 | 0.931 |
| invalid_citation | 145 | 1.0 |
| unreported_test | 145 | 0.9931 |

Perturbations are applied to statements produced by the extractive composer for the mild/significant abnormality cases; paraphrases are hand-written faithful restatements of MedlinePlus content used to measure over-strictness of the lexical support check.
