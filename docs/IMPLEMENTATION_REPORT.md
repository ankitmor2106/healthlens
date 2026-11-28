# HealthLens AI — implementation report

Date: 2026-11-28 · Environment: macOS (Apple M2, 8 cores, 16 GB RAM), Python 3.12.16 (uv), Node 20.20,
PostgreSQL 17.11 + pgvector 0.8.1 (built from source), Tesseract 5.5.5, PaddleOCR 2.10 / PaddlePaddle 3.3.1.

> Research prototype. Nothing below is evidence of clinical validity: all evaluation data is synthetic,
> no clinician reviewed the rules, cases, knowledge base or translations, and no LLM was available.

## 1. Features implemented

All 17 specified modules are implemented and wired end to end (~28.5k lines across Python, TypeScript, SQL and YAML):

* **Accounts & auth** — registration with consents, email verification, login, logout, password reset, rotating refresh
  tokens with reuse detection, lockout, profile/preferences, consent history, medical-data deletion, account deletion.
  Supabase Auth (GoTrue proxy + JWKS/HS256 verification) or a local provider with the same contract; optional Google
  sign-in via Supabase.
* **Upload & storage** — PDF/JPG/PNG by drag-and-drop, file picker or phone camera; magic-byte validation, size/page
  limits, corrupt/password-protected rejection, duplicate detection; Fernet-encrypted local storage or private Supabase
  bucket; owner-bound 5-minute signed links.
* **Document intelligence** — PyMuPDF native extraction with layout reconstruction; PaddleOCR (primary) + Tesseract
  (independent verifier) with OpenCV orientation/deskew/denoise; table-header and heuristic row parsing; identifier
  redaction; prompt-injection detection; report date/age/sex/lab metadata.
* **Verification of values** — native PDFs: clip-text + row-position check; OCR: second engine must read the same value
  on the same row (unit recovered from the second engine when the first misreads it); plausibility, magnitude, lab-flag
  and cross-test consistency checks; OCR letter/digit confusions flagged, never silently fixed.
* **Terminology & calculations** — 53-analyte catalogue (aliases, curated LOINC, validated unit factors incl. lakh/µL,
  IFCC→NGSP HbA1c), lab-interval interpretation with `<`/`>` operators and sex-specific/multi-category ranges, CKD-EPI 2021
  eGFR, Friedewald LDL (TG < 400), non-HDL, eAG, globulin, A/G, indirect bilirubin.
* **Clinical safety engine** — five urgency states, versioned YAML rules (synthetic demonstration, clearly labelled),
  symptom check, pregnancy/paediatric/old-report handling, clarification workflow, rule evaluations persisted per job;
  runs before retrieval/AI and stores a preliminary analysis immediately.
* **Medical RAG** — approved source registry with licences; connectors for MedlinePlus Connect (LOINC discovery),
  MedlinePlus health-topic web service, WHO pages and locally provided documents with metadata sidecars; robots-aware
  polite fetching; cleaning, heading-aware chunking (500/100 tokens), metadata enrichment, per-model pgvector embeddings
  with HNSW expression indexes, PostgreSQL FTS, RRF fusion, applicability filters, optional cross-encoder reranking,
  insufficient-evidence state, retrieval cache keyed by knowledge-base version; idempotent versioned ingestion with
  automated provenance review, publication and archiving; CLI and n8n workflows; 57-document seed with provenance.
* **AI interpretation** — replaceable provider: Claude (`claude-opus-5-5`, structured JSON output, server-side refusal
  fallback, bounded retries) or the deterministic evidence-extractive composer (demo mode, labelled); Pydantic-validated
  output; one verification-driven regeneration; Hindi via verified translation with number-preservation guard.
* **Independent claim verification** — result references, numbers/units, cited-passage existence (re-checked against
  the live index), sentence-level lexical support, verbatim quotes, unreported tests, direction contradictions,
  prohibited content (dosing, stopping treatment, diagnoses, false reassurance), audit trail of removals.
* **Health education** — evidence-cited sections with contraindication filters (kidney, potassium, glycaemia, heart
  failure), supplement/medication suppression, diet/lifestyle hidden during urgent states, warning signs.
* **Healthcare discovery** — Google Places (New) nearby/text search + Routes travel times, capability-first ranking,
  "emergency department not verified", coarse location never stored; explicit not-configured fallback (112 + Maps link).
* **History & trends** — search/filter/sort/paginate, status and urgency badges, retry, delete, PDF/JSON download,
  compatible-unit verified trend series.
* **Frontend** — Next.js 16 / React 19, 24 routes (public, auth, app, admin), English + Hindi (~860 keys), dark mode,
  reduced motion, mobile bottom navigation, WCAG-oriented components (urgency always icon + text).
* **Automation** — n8n workflows A–D (report analysis, knowledge ingestion, weekly updates, error handling) calling
  authenticated internal stage endpoints that share the worker's implementation.
* **Ops** — structured redacted logging, correlation IDs, audit events, rate limiting, security headers, `/health`,
  `/ready`, admin system health, Docker images, Compose stack, GitHub Actions CI, migration runner, management CLI.

## 2. Commands executed (verification)

```bash
brew install pgvector tesseract uv            # pgvector then rebuilt from source for Postgres 17 (v0.8.1)
uv python install 3.12 && uv sync --extra ml --extra ocr-paddle
createdb healthlens && createdb healthlens_test
uv run python -m app.core.migrate             # 4 migrations + RLS policies; --check → 0 pending
uv run python -m app.medical_rag.cli ingest --source {medlineplus_lab_tests,medlineplus_health_topics,who_fact_sheets} --write-snapshot
uv run python -m app.medical_rag.cli seed     # re-run → all documents "unchanged" (idempotent)
uv run ruff check app tests                    # clean
uv run pytest                                  # 120 passed
uv run python ../evaluation/run_benchmarks.py generate|clinical|rag|verification
./scripts/n8n_e2e_check.sh                     # live n8n 2.45.3 import + execution
docker build -f backend/Dockerfile --build-arg INSTALL_EXTRAS="" .   # image builds and boots
cd frontend && npm run lint && npx tsc --noEmit && npm test && npm run build
E2E_BASE_URL=http://localhost:3100 npx playwright test                 # 17 passed (port 3000 was used by another app)
```

## 3. Test results

| Suite | Result |
|---|---|
| Backend pytest (unit + integration + RLS/security, real PostgreSQL) | **120 passed** (7.3 s) |
| Frontend vitest + React Testing Library | **88 passed** (8 files) |
| Playwright e2e against live API + production frontend | **17 passed** (desktop + mobile projects; run twice) |
| Live n8n execution (workflow A drives a real job to `completed`) | **passed** |
| Clinical safety benchmark (110 synthetic cases) | 110/110 after one disclosed fix (108/110 before) |

Bugs found and fixed by the tests: login lockout and refresh-token reuse revocation were rolled back with the failing
request; JSON change tracking for job stage outputs; verifier rejecting attribution words; summary text removed by
count checks; misread OCR units; merged OCR unit/range cells.

## 4. Build results

* `npm run build` — success, 24 routes + proxy; `npx tsc --noEmit` (strict) clean; `npm run lint` 0 problems.
* Backend Docker image (`INSTALL_EXTRAS=""`) builds and serves the app; frontend Docker image (standalone) built and
  served by the frontend agent (295 MB). `docker compose config` validates.
* The full Compose stack (Postgres + ML image) was **not** started end-to-end locally (disk constraints); its services
  were validated individually.

## 5. Measured performance

Apple M2 CPU, no GPU:

| Measurement | Value |
|---|---|
| Native PDF report, full 9-stage job (warm models, cached retrieval) | p50 ≈ 0.1 s wall time; per-stage p50 2–29 ms |
| Native PDF extraction + verification + normalisation + safety (benchmark) | median 0.01 s, max 0.4 s |
| First job after start (model loading) | ≈ 17–19 s (retrieve stage) |
| Photographed / scanned page (PaddleOCR + Tesseract verification pass) | ≈ 20–96 s per page (median ≈ 36–72 s by variant) |
| Hybrid retrieval per query (bge-small) | p50 11 ms, p95 13 ms; with MiniLM reranker 677 ms; with bge-reranker-base 3.0 s |
| Retrieval latency, keyword only | p50 3.7 ms |

Core Web Vitals / Lighthouse were **not measured** (no Lighthouse run).

## 6. Evaluation results (synthetic)

See [evaluation.md](evaluation.md) for full tables.

| Benchmark | Key results |
|---|---|
| Clinical safety (110 cases) | urgency accuracy 1.00 (first run 0.982), critical-case sensitivity 1.00 (first run 0.962; the miss was *unable to assess*, never lower), false reassurance 0.00, appropriate abstention 1.00, professionally reviewed cases 0 |
| Extraction | native PDF: 680/680 values, precision 1.00, 100% verified; photo/rotated/scanned: recall 0.94–1.00, precision 1.00; blurred: recall 0.77, verified 21%; **0 wrong-but-verified values in any variant** |
| Retrieval (100 queries) | hybrid RRF P@5 0.558 / doc-recall@10 0.782 / MRR 0.962 vs vector-only 0.498 / 0.697 / 0.962 vs keyword-only 0.452 / 0.698 / 0.877; rerankers reduced P@5 (0.49–0.52) → disabled by default |
| Claim verification | 98.8% of 941 unsafe/unsupported perturbations removed (fabricated causes 93.1%, all other types ≥ 99.3%); 100% of 145 faithful composer statements kept; 7/8 hand-written paraphrases kept |
| RAG versions A (LLM without RAG) and D with an LLM, RAGAS | **not measured** — no LLM credentials |

## 7. Medical safety limitations

* Urgency rules are **synthetic demonstration rules** (not clinician-reviewed); the UI and every analysis say so.
* Knowledge base is source-verified only (automated provenance check), not clinician-approved; no India-specific
  guideline content yet (ICMR/NIN sources disabled pending reuse permission).
* All evaluation is synthetic; labels derive from the rule specification; some fixes were made after inspecting the
  same evaluation set (disclosed in docs/evaluation.md).
* Hindi safety text awaits professional translation review.
* Adults only; six lab panels; reference intervals taken from the report; age-specific intervals not modelled.
* The lexical evidence-support check misses ~7% of fabricated causal claims in testing.
* See docs/clinical-safety.md and docs/known-limitations.md.

## 8. Missing credentials / external dependencies

| Needed for | Variables | Current behaviour without it |
|---|---|---|
| Real AI explanations | `AI_PROVIDER=anthropic`, `AI_API_KEY` | Evidence-extractive composer, labelled demo |
| Facility search | `GOOGLE_MAPS_API_KEY` (Places API (New) + Routes API) | "Not configured" notice + 112 + Maps search link |
| Hosted auth/storage/DB | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL` | Local auth provider + encrypted local storage + local Postgres |
| Email delivery | `SMTP_*` | Dev mailbox (development only) |
| Clinical sign-off | Qualified clinicians for rules, KB content, evaluation cases; medical translator | Synthetic/unreviewed, labelled |

## 9. Known bugs / incomplete features

* Claude, Google Places/Routes and Supabase integrations are implemented but were never exercised against the live
  services (no credentials). Treat them as untested until run with real keys.
* n8n workflows B–D were imported but not executed end to end.
* No Content-Security-Policy on the frontend (needs nonces for Next.js inline scripts); no automated axe audit.
* Per-process rate limiter and retrieval cache; OCR is slow on CPU; PDF summaries are English-only.
* Analysis text stays in the language it was generated in (the UI offers a re-run after a language change).
* Frontend `API_URL` is fixed at build time (Docker build arg).
* Local test runs left synthetic test users/reports in the local `healthlens` database, `.dev-mailbox/` and `.data/storage`.

## 10. How to run

```bash
cp .env.example .env
createdb healthlens && createdb healthlens_test
make install && make migrate && make seed
make dev-api          # API + embedded worker on :8000 (docs at /docs)
make dev-web          # web on :3000  (or: cd frontend && npx next dev -p 3100 if :3000 is taken)
```
Make an admin: `cd backend && uv run python -m app.manage set-role --email you@example.com --role admin`.
Docker: `docker compose up -d --build` (add `--profile n8n` for orchestration, see docs/n8n.md).

## 11. How to test the complete workflow

1. `cd backend && uv run python ../evaluation/run_benchmarks.py generate` (synthetic reports).
2. Register at `/register`; open the verification link from `.dev-mailbox/` (or `GET /dev/mailbox?to=<email>`).
3. Upload `evaluation/synthetic_reports/critical_00.pdf` → processing page shows real stages → result page shows the
   emergency banner (112, ED finder) before the explanation; try `mild_05.pdf` (medical review) and `normal_00.pdf`.
4. Tick a symptom in the quick symptom check on a normal report → urgency switches to *possible emergency* immediately.
5. Upload `ocr_photo_01.photo.jpg` (OCR path, ~1 min) and `adv_03.pdf` (unreadable value → clarification form).
6. Check history (search/filter/delete), trends (after two reports with the same tests), PDF/JSON download, original
   file link, find-care (location denied → city/PIN → not-configured notice), Hindi switch, settings and privacy deletion.
7. Automated: `make test-backend`, `make test-frontend`, `make e2e`, `make eval`, `./scripts/n8n_e2e_check.sh`.
