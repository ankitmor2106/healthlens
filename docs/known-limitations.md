# Known limitations and open items

## Clinical & content (blocking for any real-world use)

1. **No clinical validation.** Urgency rules are synthetic demonstration rules; no clinician has reviewed
   them, the evaluation cases or the explanations. All evaluation results are on synthetic data with
   labels derived from the rule specification.
2. **Knowledge base is not clinician-reviewed.** 57 documents (MedlinePlus lab-test pages and health-topic
   summaries, 2 WHO fact sheets) pass only an automated provenance check. Indian sources (ICMR STWs,
   ICMR-NIN dietary guidelines, MoHFW) are registered but disabled pending reuse permission, so guidance
   is not India-specific yet.
3. **LOINC mappings** are curated by the team and pending terminology review.
4. **Hindi** safety and UI text awaits professional translation review; evidence passages are English.
5. **Scope:** six adult lab panels only. Imaging/ECG, urine, microbiology, hormones beyond thyroid,
   vitamins/iron studies, and paediatric/neonatal interpretation are explicitly unsupported (state 5).
6. Reference intervals are taken from the report; sex-specific intervals need the sex to be known, and
   age-specific intervals are not modelled.

## Missing credentials / external services (integration code complete, not exercised live)

| Integration | Status |
|---|---|
| Anthropic Claude (`AI_PROVIDER=anthropic`) | Implemented (structured outputs, server-side refusal fallback, bounded retries, verification-driven regeneration, guarded translation) and tested with a scripted provider. **Not run against the live API — no key was available.** Versions A/D of the RAG comparison that need an LLM, and RAGAS faithfulness scoring, were therefore not measured. |
| Google Places / Routes | Implemented; **not exercised live — no key**. Without a key the UI shows an explicit configuration notice, 112 and a Maps search link. |
| Supabase (Auth, Storage, Postgres) | Implemented (GoTrue proxy incl. JWKS verification, Storage REST, policies). **Not exercised against a hosted project** — development and tests used the local PostgreSQL + local auth shim that mirrors Supabase's `auth.uid()`/roles. |
| SMTP | Implemented; local runs use the dev mailbox. |
| n8n | **Verified live**: all four workflows imported into n8n 2.45.3 (Docker); workflow A, activated, drove a real upload through all nine stages to `completed` (`scripts/n8n_e2e_check.sh`). Workflows B–D were imported but not executed end-to-end (B/C trigger live re-ingestion; D needs an induced failure). |

## Technical

* OCR on CPU is slow (≈40–110 s per photographed page including the independent verification pass).
  Heavily blurred photos are not read reliably — they correctly end as *unable to assess*.
* The independent OCR check uses Tesseract; on noisy photos it sometimes cannot confirm values that
  PaddleOCR read correctly, which lowers the verified rate (safe failure: more clarification requests).
* The in-memory rate limiter and retrieval cache are per-process.
* Embedding comparison covered bge-small-en-v1.5, all-MiniLM-L6-v2 and bge-base-en-v1.5; reranker comparison covered
  ms-marco-MiniLM-L-6-v2 and bge-reranker-base. Neither reranker helped on this knowledge base, so reranking is off by
  default. BGE-M3 and bge-reranker-v2-m3 (≈2.3 GB each) were not evaluated because of local disk constraints.
* Retrieval relevance labels are document-level (analyte ↔ document from source metadata), a coarse proxy for passage
  relevance; the evidence-support check in the verifier is lexical, and caught 93% of injected fabricated causal claims —
  an NLI-style entailment model would be a stronger secondary check.
* The evidence-extractive composer (demo mode) produces quotation-heavy explanations; the LLM provider
  is required for fluent plain-language synthesis.
* PDF summaries are English-only (no embedded Devanagari font).
