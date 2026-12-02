# Architecture

HealthLens AI is a monorepo with a Next.js frontend, a FastAPI backend (API + worker), PostgreSQL
with pgvector (Supabase-compatible schema, RLS and storage), and optional n8n orchestration.

```
Browser ──HTTPS──▶ Next.js (frontend/)  ── rewrites /api/v1/* ──▶ FastAPI API (backend/app)
                     httpOnly session cookies, CSRF header          │  auth · validation · RLS-scoped DB sessions
                                                                    │
                       ┌────────────────────────────────────────────┤
                       ▼                                            ▼
             Analysis worker (python -m app.worker)       n8n (optional orchestrator)
             polls jobs with SKIP LOCKED                  calls /internal/v1/jobs/{id}/stages/{stage}
                       │                                   (HMAC / bearer secret, opaque ids only)
                       ▼
        Pipeline stages (app/services/pipeline.py — single implementation used by both)
        validate → extract → verify_extraction → normalize → safety → retrieve → interpret → verify_claims → finalize
                       │
   ┌───────────────────┼───────────────────────────────┬──────────────────────────────┐
   ▼                   ▼                               ▼                              ▼
 Document          Clinical engine                 Medical RAG                    AI interpretation
 intelligence      (deterministic)                 (hybrid retrieval)             + verification
 PyMuPDF,          catalog/LOINC, units,           pgvector + Postgres FTS,       provider (Claude | extractive),
 PaddleOCR +       reference intervals,            RRF fusion, cross-encoder      schema validation, claim verifier,
 Tesseract,        calculations, consistency,      reranking, applicability       education contraindication filter
 OpenCV            safety rules (YAML, versioned)  filters, insufficiency state
```

## Modules (backend/app)

| # | Module | Location |
|---|---|---|
| 1 | Responsive web application | `frontend/` |
| 2 | Authentication & accounts | `security/auth_providers.py` (Supabase GoTrue proxy + local provider), `security/auth.py`, `api/v1/auth.py`, `api/v1/profile.py` |
| 3 | Report upload service | `api/v1/reports.py`, `document_intelligence/validation.py`, `services/storage.py` |
| 4 | Document intelligence | `document_intelligence/{pipeline,layout,lab_parser,ocr,preprocessing}.py` |
| 5 | Terminology normalisation | `clinical_engine/{catalog,units}.py`, `knowledge_base/clinical_rules/analyte_catalog.yaml` |
| 6 | Numerical verification | `clinical_engine/{values,normalization,calculations}.py`, `document_intelligence/pipeline.py::verify_*` |
| 7 | Knowledge ingestion | `medical_rag/{ingestion,store,text,sources,cli}.py`, `medical_rag/connectors/` |
| 8 | Hybrid retrieval | `medical_rag/{retrieval,query_builder,models}.py` |
| 9 | AI interpretation | `ai/{interpreter,prompts,schemas,extractive}.py`, `ai/providers/` |
| 10 | Clinical safety engine | `clinical_engine/{safety,messages}.py`, `knowledge_base/clinical_rules/demo_rules_v1.yaml`, `services/rules_sync.py` |
| 11 | Evidence & citation verification | `verification/engine.py`, `services/pipeline.py::stage_verify_claims` |
| 12 | Health education | `education/engine.py` |
| 13 | Healthcare facility discovery | `services/facilities.py`, `api/v1/misc.py` |
| 14 | Report history & trends | `api/v1/reports.py`, `services/trends.py` |
| 15 | n8n automation | `automation/n8n/*.json`, `api/v1/internal.py`, `scripts/build_n8n_workflows.py` |
| 16 | Monitoring, logging, errors | `core/logging.py` (JSON + redaction), `middleware/http.py`, `services/audit.py`, `/ready`, admin system health |
| 17 | Testing & evaluation | `backend/tests/`, `frontend/tests/`, `evaluation/` |

## Key design decisions

* **Safety before AI.** The safety stage runs before retrieval or any model call and immediately
  stores a preliminary analysis; verified emergency warnings never depend on RAG or LLM availability.
  Retrieval/LLM failures fail the job explicitly but keep the safety result visible (`failed_safe`).
* **Deterministic numbers.** Values, unit conversions, reference comparisons and calculations are
  pure Python; the LLM never compares numbers. Original values/units are preserved next to
  normalised ones.
* **Two independent readings.** Native PDF values are verified by an independent clip-text and row
  position check; OCR values require agreement from a second OCR engine on the same row
  (PaddleOCR primary, Tesseract secondary). Disagreement → `conflict` → never used as verified.
* **Uncertainty is never lower urgency.** Unverifiable safety-relevant values, unsupported reports,
  missing reference intervals, paediatric reports and contradictory values produce
  *Unable to assess* (and a clarification request when the user can resolve it).
* **Defence in depth for data isolation.** Every user request runs in a DB transaction that switches
  to the `authenticated` role with `request.jwt.claims` set, so PostgreSQL RLS enforces ownership even
  if application code were wrong; queries also filter by owner explicitly.
* **Prompt-injection resistance.** Raw document text never reaches the LLM — only catalogue-normalised
  test names, values and units. Instruction-like text in documents is detected and flagged.
* **Replaceable providers.** Auth (local | Supabase), storage (encrypted local | Supabase Storage),
  LLM (Claude | evidence-extractive composer), OCR (Paddle | Tesseract), embeddings (any
  sentence-transformers model; per-model pgvector indexes) and orchestration (worker | n8n).

## Data model

See `database/migrations/*.sql`. User-owned tables (`reports`, `report_pages`,
`extracted_test_results`, `report_analysis_jobs`, `report_analyses`, `analysis_findings`,
`analysis_citations`, `clinical_rule_evaluations`, `consents`, `family_members`, `user_preferences`,
`user_feedback`, `profiles`) have owner RLS policies. A family member profile belongs to the
signed-in account; report rows keep that account as owner and may also point to one of its family
profiles. A composite foreign key prevents linking a report to a family profile owned by another
account. Knowledge-base, rule and system tables are not readable by users at all. Deleting a report
cascades to all derived rows and its stored file; deleting all medical data also removes family
profiles, while archiving a family profile preserves its reports. Deleting an account removes the
auth user (cascading to everything) while `audit_events.user_id` is nulled.
