"""Compile benchmark summaries into docs/evaluation.md (run after run_benchmarks.py)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

EVAL = Path(__file__).resolve().parent
DOCS = EVAL.parent / "docs"

INTRO = f"""# Evaluation results

Generated {date.today().isoformat()} by `evaluation/run_benchmarks.py` + `evaluation/compile_results.py`.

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
"""


def section(title: str, path: Path) -> str:
    if not path.exists():
        return f"\n## {title}\n\n_Not run._\n"
    body = path.read_text().split("\n", 1)[1] if path.read_text().startswith("#") else path.read_text()
    return f"\n## {title}\n{body}"


def main() -> None:
    parts = [INTRO]
    parts.append(section("Clinical safety benchmark", EVAL / "clinical_benchmark" / "summary.md"))
    parts.append(section("Document extraction benchmark", EVAL / "extraction_benchmark" / "summary.md"))
    parts.append("\n`Wrong but verified` counts extracted values that were marked verified but did not match the ground truth — "
                 "the most safety-relevant extraction metric.\n")
    parts.append(section("Retrieval benchmark (RAG versions B/C)", EVAL / "rag_benchmark" / "summary.md"))
    parts.append("\nQueries: “What does a high/low *<test>* blood test result mean?” for every catalogue analyte with at least one "
                 "relevant document. A retrieved passage is relevant when its document is linked to the analyte by source metadata "
                 "(MedlinePlus Connect LOINC discovery / registry topic mapping), which is independent of the retriever. "
                 "`keyword_only` = PostgreSQL full-text search; `vector_only` = basic vector RAG (version B); `hybrid_rrf` and "
                 "`hybrid_rrf_rerank` = hybrid RAG with reranking (version C).\n")
    parts.append(section("Claim verification benchmark (version D safeguards)", EVAL / "rag_benchmark" / "verification_summary.md"))
    parts.append("\nPerturbations are applied to statements produced by the extractive composer for the mild/significant "
                 "abnormality cases; paraphrases are hand-written faithful restatements of MedlinePlus content used to measure "
                 "over-strictness of the lexical support check.\n")
    (DOCS / "evaluation.md").write_text("".join(parts))
    print("wrote docs/evaluation.md")


if __name__ == "__main__":
    main()
