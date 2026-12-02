# Security & privacy

> HealthLens AI is a **research prototype**. Nothing here is a claim of legal, regulatory (DPDP Act
> 2023, CDSCO medical-device rules) or security compliance; those require formal assessment.

## Controls implemented

| Area | Control |
|---|---|
| Authentication | Supabase Auth (GoTrue) proxied server-side, or the local provider (Argon2id hashes, email verification, single-use reset tokens, rotating refresh tokens with reuse detection, 5-attempt lockout). Tokens live in httpOnly cookies (`SameSite=Lax/Strict`, `Secure` in production). |
| CSRF | Double-submit token (`hl_csrf` cookie + `X-CSRF-Token` header) required for every cookie-authenticated mutating request. |
| Authorisation | Every protected endpoint verifies the JWT and ownership; DB sessions run as the `authenticated` role with `request.jwt.claims`, so **Row Level Security** enforces ownership in PostgreSQL as a second layer. Family profiles and their reports remain private to the owning account; a family profile is not a separate login. Admins never get patient-record access (admin APIs return aggregates only). |
| Storage | Private Supabase bucket (owner-folder storage policies) or local Fernet-encrypted files; downloads only via short-lived (5 min) signed links bound to the owner. |
| Uploads | Magic-byte type detection (extension/MIME not trusted), size and page limits, password-protected/corrupt PDF rejection, decompression-bomb guard, sanitised display names. |
| Internal APIs | n8n ↔ backend calls require HMAC-SHA256 signatures (timestamped, 5-min skew) or the shared bearer secret; only opaque job/source IDs are exchanged. n8n is bound to localhost and stores no successful execution data. |
| Abuse | Per-IP rate limits (auth 10/min, uploads 30/h, care search 10/min, default 120/min), body-size limit, account lockout. |
| Headers | CSP `default-src 'none'` on API responses, `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy, HSTS when secure cookies are on, `Cache-Control: no-store` for API responses. CORS restricted to configured origins. |
| Logging | Structured JSON logs with redaction of tokens, emails, phone numbers and medical fields; path templates only (no query strings); tracebacks never returned to users. Audit events record security-relevant actions with an allow-list of non-medical metadata. |
| Prompt injection | When the current AI-processing consent for report text is granted, extracted report text may be sent to the configured LLM after common identifier fields are redacted; the original file is not sent. Document instructions are treated as untrusted data, and evidence passages are marked as data in the system prompt. |
| Data minimisation | Common identifier fields (name, phone, address, IDs, staff names, dates and location labels) are redacted from stored page text and before AI processing; OCR may miss identifying details. Intermediate pipeline data is dropped after completion; precise location is coarsened to ~100 m, used once and never stored; maps queries never include medical data. |
| External AI | With current AI-processing consent, extracted report text and verified findings may be sent after common identifier fields are redacted (never the uploaded file). Review the configured provider's API terms before enabling `AI_PROVIDER=gemini` or `anthropic`. The [Gemini Developer API pricing page](https://ai.google.dev/gemini-api/docs/pricing) currently marks free-tier prompts and responses as used to improve products; do not send real medical reports through that tier. Confirm the current terms and deployment tier before launch. |
| Secrets | Server-only env vars; browser config is limited to `NEXT_PUBLIC_*` and `/api/v1/config/public`. Startup validation refuses unsafe production configurations (demo mode, default JWT secret, insecure cookies, missing storage key, hashing embedder). |
| Deletion | Report deletion and "delete all medical data" hard-delete DB rows and files immediately; deleting all medical data also deletes family profiles, care requests, nutrition goals, wellness logs and the membership preview tier. Archiving a family profile preserves its linked report history; account deletion also deletes the auth user. |

## Retention policy (prototype)

| Data | Retention |
|---|---|
| Uploaded reports, extracted results, analyses | Until the user deletes them or their account |
| Family profiles | Until the user deletes all medical data or deletes their account; archiving hides a profile from new uploads but retains its details and report links |
| Care requests, nutrition goals and wellness logs | Until the user deletes all medical data or deletes their account |
| Raw extracted rows on completed jobs | Kept with the job (needed to re-run analysis after a context update); deleted with the report |
| Location | Not stored |
| Audit events | Retained; contain no medical content; user id nulled on account deletion |
| n8n executions | Successful runs not saved; failed runs pruned after 72 h |
| Dev mailbox (local only) | Local files under `.dev-mailbox/`; never used in production |

## Tested

`backend/tests/integration/test_security_and_rls.py` and `test_report_workflow.py` cover cross-account
API access, RLS isolation at the SQL level (select/update/delete/insert-for-others/role escalation),
restricted tables, CSRF, unauthenticated access, lockout, password reset, refresh-token reuse,
internal-endpoint authentication (bearer, HMAC, stale signatures), rate limiting, signed-link owner
binding, malicious/corrupt uploads, prompt-injection flagging and account deletion removing files.
