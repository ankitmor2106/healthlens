# API reference

Interactive docs: `http://localhost:8000/docs` (disabled in production). Machine-readable spec:
[`docs/openapi.json`](openapi.json) (`make openapi`).

## Conventions

* JSON, snake_case. Browser clients authenticate with httpOnly cookies set by `/api/v1/auth/*` and must
  send `X-CSRF-Token: <hl_csrf cookie>` on POST/PATCH/DELETE. API clients may send
  `Authorization: Bearer <access token>` (no CSRF needed).
* Errors: `{"error": {"code": "machine_code", "message": "user-safe text", "details": {...}, "correlation_id": "..."}}`.
  Messages never contain stack traces, medical content or provider responses. Every response carries
  `X-Correlation-ID`.
* Lists: `{"items": [...], "total": n, "page": p, "page_size": s}`.
* Rate limits return `429` with `Retry-After`.

## Endpoints

| Method & path | Purpose |
|---|---|
| `POST /api/v1/auth/register` · `login` · `logout` · `refresh` | Account & session (cookies) |
| `POST /api/v1/auth/forgot-password` · `reset-password` · `verify-email` · `resend-verification` | Account recovery & verification (non-enumerating) |
| `POST /api/v1/auth/session` · `GET /api/v1/auth/oauth/{provider}` · `GET /api/v1/auth/me` | Supabase callback adoption, Google OAuth URL, current user |
| `GET/PATCH /api/v1/profile` | Profile, demographics used for interpretation, language/theme |
| `GET/POST /api/v1/family-members` · `PATCH/DELETE /api/v1/family-members/{id}` · `POST /api/v1/family-members/{id}/restore` | Private family profiles; delete archives a profile and preserves its reports |
| `GET/POST /api/v1/consents` | Append-only consent history |
| `GET/PUT /api/v1/membership` | Read or select a free, Premium, or Personal Care preview tier; selecting a tier does not charge the user |
| `GET/POST /api/v1/care/requests` · `POST /api/v1/care/requests/{id}/cancel` | Save or cancel a consultation or personal-care intake request; requests are not confirmed bookings |
| `GET/PUT /api/v1/care/plans` | Read or save a user-entered nutrition goal record (Personal Care preview) |
| `GET/PUT /api/v1/wellness/logs` | Read or save manually entered steps, sleep, hydration and wellbeing logs |
| `DELETE /api/v1/medical-data` · `DELETE /api/v1/account` | Body `{"confirm": "DELETE"}`; also removes care requests, nutrition goals, wellness logs and the selected preview tier |
| `POST /api/v1/reports` | Multipart upload (`file`, `upload_source`, `consent_medical_processing`, `subject_is_account_holder`, optional `family_member_id`) → report + queued job; duplicate files return the existing report for that person (`duplicate: true`) |
| `GET /api/v1/reports` | History with `q`, `report_type`, `status`, `date_from`, `date_to`, `family_member_id`, `sort`, pagination |
| `GET/DELETE /api/v1/reports/{id}` | Report details + extracted results / hard delete |
| `POST /api/v1/reports/{id}/analyze` | Re-run analysis (returns the active job if one exists) |
| `GET /api/v1/reports/{id}/analysis` | Latest analysis (`preliminary` → available as soon as safety ran; `completed`; `failed_safe`) |
| `GET /api/v1/reports/{id}/analysis/download?format=pdf\|json` | Downloadable summary |
| `GET /api/v1/reports/{id}/file` | Short-lived signed link to the original document |
| `POST /api/v1/reports/{id}/context` | Emergency symptom check / context → immediate deterministic safety reassessment |
| `GET /api/v1/jobs/{id}` | Job status with per-stage progress, preliminary urgency, clarification items |
| `POST /api/v1/jobs/{id}/retry` · `cancel` · `clarify` | Retry failed jobs, cancel, confirm/correct/exclude unverified values |
| `GET /api/v1/trends?analyte=&family_member_id=` | Compatible verified series for the account holder by default, or the selected family member |
| `POST /api/v1/medical-care/search` | Facility discovery (coordinates with consent, or city/PIN) |
| `GET /api/v1/files/{token}` | Signed local-storage download (owner-bound) |
| `POST /api/v1/feedback` | User feedback |
| `GET /api/v1/config/public` | Browser-safe configuration |
| `GET /api/v1/admin/...` | Role `admin` / `clinical_reviewer`: sources, ingestion, documents & review, clinical rules, evaluations, system health (aggregates only) |
| `/internal/v1/...` | n8n only (HMAC or bearer secret): job status, run stage, fail, error reports, knowledge sources/ingest/jobs/review queue |
| `GET /health` · `GET /ready` | Liveness / readiness (database, knowledge base, models, configuration) |

## Job stages

`validate → extract → verify_extraction → normalize → safety → retrieve → interpret → verify_claims → finalize`.
UI labels: uploading, extracting, verifying_results, checking_safety, retrieving_evidence,
generating_explanations, checking_citations, saving. Status values: `queued`, `processing`,
`requires_clarification`, `completed`, `failed`, `cancelled` — an analysis is never marked
completed before verification and saving succeed.

## Membership preview limits

Tier selection is for trying the interface only; there is no payment or subscription processor.
Consultation submissions are pending requests, not scheduled appointments, and no provider
directory, clinician portal, report-sharing service or video-call connection is active. User-entered
nutrition goals are personal records, not generated diet advice. Wellness logs are manual; Apple
Health, Health Connect, pharmacy delivery and wearable integrations are not connected. All added
records are owner-scoped by row-level security, and administrators cannot read patient records.
