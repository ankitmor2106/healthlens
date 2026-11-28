# HealthLens AI

**Understand your health. Know your next step.**

HealthLens AI explains laboratory reports (CBC, lipid profile, glucose/HbA1c, liver, kidney and thyroid
tests) in plain English or Hindi. It extracts values from PDFs and photos, verifies every number
against the original document with two independent methods, compares results with the laboratory's
own reference intervals, runs a deterministic clinical-safety engine *before* any AI step, retrieves
evidence from an approved medical knowledge base (hybrid pgvector + full-text search with reranking),
and produces cited explanations that are independently verified claim-by-claim. When prompt care
may be needed it shows emergency guidance (112) immediately and helps find nearby facilities.

> ⚠️ **Research prototype — not a medical device.** Urgency rules are *synthetic demonstration rules*
> that no clinician has validated; the knowledge base is source-verified but not clinician-reviewed;
> Hindi safety text awaits professional translation review. Use synthetic or properly authorised
> de-identified data only. See [docs/clinical-safety.md](docs/clinical-safety.md).

## What's in the repo

| Path | Contents |
|---|---|
| `frontend/` | Next.js 16 (App Router, TypeScript strict, Tailwind v4, shadcn/ui, TanStack Query, next-intl en/hi, Recharts) |
| `backend/` | FastAPI API + worker: document intelligence, clinical engine, medical RAG, AI interpretation, verification, education, facility search |
| `database/` | SQL migrations (Supabase-compatible), RLS policies, Supabase Storage policies, local auth shim |
| `knowledge_base/` | Source registry, seed snapshots with provenance, analyte catalog (LOINC/units), synthetic demonstration safety rules |
| `automation/n8n/` | Importable n8n workflows A–D (+ generator script in `scripts/`) |
| `evaluation/` | 110 synthetic cases, generator, extraction / clinical-safety / retrieval / claim-verification benchmarks and results |
| `docs/` | Architecture, API (OpenAPI), security & privacy, clinical safety, n8n, deployment, evaluation, limitations, implementation report |

## Quick start (local, no paid services required)

Prerequisites: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20, PostgreSQL 17 with
[pgvector](https://github.com/pgvector/pgvector), Tesseract (`brew install tesseract` /
`apt install tesseract-ocr`). PaddleOCR is installed as an optional extra.

```bash
cp .env.example .env                       # defaults work locally (demo mode, local auth, extractive AI)
createdb healthlens && createdb healthlens_test
make install                               # uv sync (+ml, +ocr-paddle) and npm ci
make migrate                               # migrations + RLS policies
make seed                                  # knowledge base from committed snapshots (downloads the embedding model once)
make dev-api                               # http://localhost:8000/docs  (embedded worker processes uploads)
make dev-web                               # http://localhost:3000
```

Register at http://localhost:3000/register. Without SMTP, verification and reset emails are written to
`.dev-mailbox/` (and exposed at `GET /dev/mailbox` in development only). Try uploading a report from
`evaluation/synthetic_reports/` (generate them with `make eval` or
`cd backend && uv run python ../evaluation/run_benchmarks.py generate`), e.g. `critical_00.pdf`
(critical potassium → emergency guidance) or `mild_05.pdf` (raised ALT → medical review).

### Docker

```bash
cp .env.example .env    # set STORAGE_ENCRYPTION_KEY and LOCAL_JWT_SECRET
docker compose up -d --build          # postgres, migrate, seed, backend, worker, frontend
docker compose --profile n8n up -d    # optional n8n orchestration (see docs/n8n.md)
```

### Hosted Supabase

Set `AUTH_PROVIDER=supabase`, `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
`SUPABASE_SERVICE_ROLE_KEY` and `DATABASE_URL` (Supabase connection string), then `make migrate`
(it detects Supabase, skips the local auth shim and applies the private-bucket storage policies).
Configure the Supabase Auth redirect URL to `${APP_URL}/auth/callback`.

### Real integrations

| Feature | Variables | Without them |
|---|---|---|
| AI explanations | `AI_PROVIDER=gemini` + `AI_API_KEY` + `AI_MODEL` (a Gemini model id), or `AI_PROVIDER=anthropic` (default model `claude-opus-5-5`) | Evidence-extractive composer (no LLM), clearly labelled as demo |
| Facility search | `GOOGLE_MAPS_API_KEY` (Places API (New) + Routes API) | Explicit "not configured" notice, 112 and a Google Maps search link — never fake facilities |
| Email | `SMTP_*` | Dev mailbox (development only) |
| n8n | `ORCHESTRATOR=n8n`, `N8N_WEBHOOK_URL`, `INTERNAL_WEBHOOK_SECRET` | Built-in database-backed worker |

Production mode (`APP_ENV=production`) refuses to start with demo mode, the extractive provider,
default secrets, insecure cookies or test-only embeddings.

## Testing

```bash
make test-backend     # pytest: unit + integration + RLS/security (database healthlens_test)
make test-frontend    # vitest
make e2e              # Playwright (API on :8000 and web on :3000 must be running)
make eval             # synthetic benchmarks → evaluation/*/summary.md
```

## Documentation

* [Architecture](docs/architecture.md) · [API](docs/api.md) ([OpenAPI](docs/openapi.json))
* [Clinical safety](docs/clinical-safety.md) · [Security & privacy](docs/security-privacy.md)
* [Knowledge base provenance](knowledge_base/seed_data/README.md) · [n8n](docs/n8n.md)
* [Evaluation results](docs/evaluation.md) · [Deployment](docs/deployment.md)
* [Known limitations](docs/known-limitations.md) · [Implementation report](docs/IMPLEMENTATION_REPORT.md)
