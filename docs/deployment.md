# Deployment

## Topology

* **Frontend**: Next.js standalone server (`frontend/Dockerfile`) behind HTTPS. `API_URL` points to the
  backend on the private network; the browser only talks to the frontend origin.
* **Backend API**: `backend/Dockerfile` (uvicorn). Run ≥2 replicas behind the proxy. Note: the built-in
  rate limiter is per-process — use a shared limiter (e.g. at the proxy) when scaling out.
* **Worker**: same image, `python -m app.worker`, scaled independently (OCR/embeddings are CPU heavy; give
  it 2–4 GB RAM). Jobs are claimed with `FOR UPDATE SKIP LOCKED`; stale jobs are recovered after
  `JOB_STALE_AFTER_SECONDS`.
* **Database**: Supabase (recommended) or PostgreSQL 17 + pgvector ≥ 0.8. Run `python -m app.core.migrate`
  on each release (idempotent, checksummed).
* **Storage**: Supabase private bucket `medical-reports` (created by `database/policies/supabase_storage.sql`).
* **n8n** (optional): private network only, `N8N_ENCRYPTION_KEY` set, editor not exposed publicly.
* **Models**: the embedding/reranker models download into the `models` volume on first use; pre-warm by
  running `make seed` in the image.

## Production checklist

- [ ] `APP_ENV=production`, `DEMO_MODE=false`, `COOKIE_SECURE=true`, HTTPS everywhere (HSTS on)
- [ ] `AUTH_PROVIDER=supabase` (or local with SMTP + strong `LOCAL_JWT_SECRET`)
- [ ] `STORAGE_BACKEND=supabase` (or local with `STORAGE_ENCRYPTION_KEY` on encrypted disks)
- [ ] `AI_PROVIDER=anthropic` with a key whose terms cover this use; review data-processing terms
- [ ] `GOOGLE_MAPS_API_KEY` restricted to server IPs and the Places/Routes APIs
- [ ] `INTERNAL_WEBHOOK_SECRET` (≥32 random bytes) if n8n is used
- [ ] Clinically approved rules replace `demo_rules_v1.yaml`; clinician-approved knowledge content
- [ ] Professional review of Hindi safety translations
- [ ] Backups + point-in-time recovery for the database; storage lifecycle aligned with the retention policy
- [ ] Log shipping with the built-in redaction left enabled; alerting on `/ready` and job failure rates
- [ ] Privacy notice, consent text and DPDP-aligned processes reviewed by counsel

## CI/CD

`.github/workflows/ci.yml` runs backend lint, migrations (twice, to prove idempotency), the pytest
suite (incl. RLS/security tests) with coverage, n8n workflow reproducibility, pip-audit, frontend lint,
typecheck, unit tests, production build, npm audit and Playwright end-to-end tests against a live stack.
