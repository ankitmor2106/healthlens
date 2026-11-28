# HealthLens AI — frontend

> Understand your health. Know your next step.

Next.js 16 (App Router) web app for **HealthLens AI**, an AI-assisted lab-report explanation
service for India (English + हिन्दी). **Research prototype — not a medical device.**

The FastAPI backend (`../backend`) does all the work (extraction, deterministic safety rules,
retrieval, explanation, verification). This app is a backend-for-frontend client: the browser
only talks to same-origin `/api/v1/*`, which Next.js rewrites to the API.

## Quick start

```bash
# 1. backend (from the repo root; Postgres running, DB migrated and seeded)
cd backend && DATABASE_URL=postgresql://localhost:5432/healthlens RATE_LIMIT_ENABLED=false \
  uv run uvicorn app.main:app --port 8000

# 2. frontend
cd frontend
cp .env.example .env.local      # optional; defaults work locally
npm ci
npm run dev                     # http://localhost:3000
```

Locally the backend runs without SMTP: verification / reset emails are written to the dev
mailbox and can be read at `http://localhost:3000/dev/mailbox?to=<email>` (proxied).

## Scripts

| Script | What it does |
| --- | --- |
| `npm run dev` | Dev server (Turbopack) on port 3000 (`-- --port 3100` to change) |
| `npm run build` | Production build (`output: "standalone"`) |
| `npm start` | Serve the production build (`next start`; with `output: "standalone"` Next prints a warning — production images run `node server.js` from `.next/standalone`, see Dockerfile) |
| `npm run lint` | ESLint CLI (flat config, `eslint-config-next` core-web-vitals + TypeScript), zero warnings allowed |
| `npm run typecheck` | `tsc --noEmit` (strict) |
| `npm test` | Vitest unit/component tests (jsdom) |
| `npm run test:e2e` | Playwright end-to-end tests (needs the backend; see below) |
| `npm run openapi` | Regenerates `openapi.json` from the backend (reference only; types are hand-written in `src/lib/api/types.ts`) |

## Environment variables

| Variable | Scope | Default | Purpose |
| --- | --- | --- | --- |
| `API_URL` | server only | `http://localhost:8000` | Backend base URL used by the `/api/v1/:path*` and `/dev/:path*` rewrites. Compiled into the routes manifest by `next build`, so set it **at build time** for production / Docker. |
| `NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY` | browser | empty | Optional Google Maps **Embed** API key. When set, `/find-care` shows an embedded map after a search. Restrict it by HTTP referrer. |
| `E2E_BASE_URL` | tests | `http://localhost:3000` | Where Playwright points. |

Only `NEXT_PUBLIC_*` variables reach the browser. No secrets are needed by the frontend: the
Google Places key, AI keys and auth secrets live in the backend.

## Architecture

```
src/
  proxy.ts                 Optimistic route protection (Next 16 "proxy", formerly middleware)
  i18n/                    next-intl config: locale from the NEXT_LOCALE cookie, no URL prefix
  app/
    (public)/              Landing, about, how-it-works, privacy, terms, medical-limitations
    (auth)/                Login, register, forgot/reset password, verify-email, auth/callback
    (app)/                 Authenticated shell: dashboard, upload, reports, reports/[id],
                           reports/[id]/processing, trends, find-care, profile, settings, admin
  components/
    ui/                    shadcn/ui-style primitives on Radix (button, dialog, accordion, tabs…)
    layout/                App shell (collapsible sidebar, mobile bottom nav), headers, footer
    safety/                Urgency badge/summary, emergency banner, symptom check
    results/               Result cards/table, verification badges, citations, analysis sections
    reports/               Upload form, stage list, clarification form, status badge
    trends/                Recharts line chart (lazy-loaded with next/dynamic)
  lib/
    api/client.ts          fetch wrapper: same-origin, credentials, CSRF header, refresh-and-retry
    api/upload.ts          XHR upload with real byte progress (same CSRF/refresh contract)
    api/endpoints.ts       Typed API functions; api/types.ts mirrors backend schemas
messages/en.json, hi.json  All UI text (key parity is unit-tested)
tests/unit                 Vitest + Testing Library
tests/e2e                  Playwright (+ synthetic report fixtures)
```

### Auth & API contract
* Cookies are set by the backend: httpOnly `hl_access` (path `/`), httpOnly `hl_refresh`
  (path `/api/v1/auth`) and readable `hl_csrf`. Every non-GET request sends
  `X-CSRF-Token: <hl_csrf>` with `credentials: "include"`.
* On `401` with `token_expired | not_authenticated | invalid_token` the client calls
  `POST /api/v1/auth/refresh` once (shared between concurrent requests) and retries; if that
  fails it redirects to `/login?next=<path>` (`next` is validated against open redirects).
* `proxy.ts` only checks for session cookies. Because `hl_refresh` is path-scoped to
  `/api/v1/auth` (never sent with page requests), the readable `hl_csrf` cookie — which has the
  refresh token's lifetime — is also accepted as a "refreshable session may exist" signal.
  Real enforcement is the backend.
* Errors use `{error: {code, message, details?, correlation_id?}}`. `message` is shown as-is
  (already user-safe); specific codes (`email_not_verified`, `account_locked`, `weak_password`,
  upload validation codes, `facility_search_not_configured`, `analysis_not_ready`, …) get
  dedicated UI. Validation errors map `details.fields` onto form fields.
* After sign-in/sign-out/account deletion the app does a full navigation so no cached data from
  another session survives; the profile's language/theme/motion preferences are adopted at sign-in.

### Safety-first UI
* Five urgency states, each with an icon **and** text label (never colour alone):
  1 Lower apparent urgency · 2 Medical review recommended · 3 Urgent medical review ·
  4 Possible emergency · 5 Unable to assess.
* Urgent/emergency → high-contrast banner (`role="alert"`), large `tel:112` button, the
  backend's `emergency_instructions`, and a "find nearest emergency department" link. It is
  shown on the processing page as soon as the job reports `preliminary_urgency`, before the
  explanation exists.
* The symptom check (9 symptom codes from `knowledge_base/clinical_rules/demo_rules_v1.yaml`)
  posts to `/reports/{id}/context` and applies the returned deterministic `safety` immediately;
  the background re-analysis is polled and the previous explanation stays visible meanwhile.
* Processing shows only real job stages (no invented percentages), survives refreshes (job id
  from the report's `latest_job`), handles clarification, failure + retry, and cancellation.
* Results follow the required order (emergency → summary → next step → findings → results →
  explanations → education → follow-up → sources → original → download → find care) with
  progressive disclosure, and always show limitations, generation mode ("Explanations assembled
  from approved sources without an AI model" in extractive mode) and the prototype disclaimer.
* `/find-care` explains location use *before* calling `navigator.geolocation` (10 s timeout),
  handles denied/timeout/unavailable, offers city/PIN search, and when the server has no Google
  key shows a configuration notice, 112 and a Google Maps search link built only from what the
  user typed. When the public config says search is not configured, location is never requested.
  No sample facilities are ever shown.

### Design system
Tokens live in `src/app/globals.css` (`:root` and `.dark`) and are exposed to Tailwind v4 via
`@theme inline`. Brand teal `#0D9488`, dark teal `#0F766E`, light teal `#F0FDFA`, status colours
success `#16A34A`, warning `#D97706`, urgent `#EA580C`, emergency `#DC2626`.
For WCAG 2.2 AA, filled buttons and links use dark teal (white on `#0D9488` is only 3.7:1) and
each status colour has a darker `-strong` variant for text. Inter (+ Noto Sans Devanagari for
Hindi) via `next/font`. Theme (system/light/dark) and reduced motion are stored in the profile
and mirrored in cookies so the server renders the right theme without a flash; framer-motion
uses `MotionConfig reducedMotion`, and CSS honours both the OS setting and the in-app switch.

### Accessibility
Skip link, landmarks, labelled controls with `aria-describedby` hints/errors, visible focus
rings, ≥44 px touch targets, `aria-live` for job progress / symptom results / uploads,
accessible Radix dialogs, table alternatives for charts, no horizontal scrolling down to 320 px
(every page was swept at 320/375/390/430/768/1024/1280/1440/1920 px in English and Hindi during
development; the mobile e2e spec asserts it).

## Internationalisation
* `next-intl` without i18n routing; the locale comes from the `NEXT_LOCALE` cookie. The header
  switcher (and Settings) sets the cookie, PATCHes `profile.language` when signed in and
  refreshes server components. `messages/*.json` are type-checked (`src/global.d.ts`) so a
  missing key is a compile error; en/hi key parity is unit-tested.
* Test names, values, units and citations are shown exactly as returned by the API. Safety text
  inside an analysis (headline, reasons, instructions) comes from the backend in the language of
  the profile when the analysis ran; if it differs from the UI language, the results page offers
  to re-run the analysis.

### ⚠️ Hindi translations pending professional review
All Hindi in `messages/hi.json` was written for this prototype and **must be reviewed by a
qualified medical translator before any real-world use**. The following keys are
safety-critical and should be reviewed first:

`urgency.*`, `emergency.*`, `symptoms.*`, `care.emergencyBanner*`, `care.edUnverified`,
`care.location*`, `results.prototypeDisclaimer`, `results.dietHidden`,
`results.warningSignsNote`, `results.generation.*`, `results.preliminary*`,
`results.failedSafe*`, `processing.preliminary*`, `processing.failed*`, `clarification.*`,
`limitationsPage.*`, `termsPage.sections.emergency`, `footer.disclaimer`,
`common.researchNotice*`, `verification.*`.

## Testing

### Unit / component (Vitest)
`npm test` — API client (CSRF header, single shared refresh, retry, redirect, error parsing),
urgency labels/icons in both languages and the emergency banner, upload validation from public
config, stage collapsing + stage list + clarification form, symptom check, result cards/table and
verification badges, citation chips, language switching and message parity.

### End-to-end (Playwright)
Requires the backend on :8000 (rate limiting off) and Postgres. Only the Chromium headless
shell is needed: `npx playwright install --only-shell chromium`.

```bash
npm run test:e2e                                   # starts `npm run dev` on :3000 if nothing is running
E2E_BASE_URL=http://localhost:3100 npm run test:e2e   # if port 3000 is taken
```

Specs: register → verify via `/dev/mailbox` → login; upload a synthetic report → processing →
results (+ symptom check escalation, critical value banner); clarification of unverified values
(OCR-dependent, skipped if no clarification is requested); history search/open/delete; trends;
find-care location-denied + manual fallback + not-configured notice; mobile navigation; language
switching (visitor + profile); settings (theme, reduced motion, consents, delete data); admin
console (with mocked admin API responses, since granting the admin role needs a DB change).

Fixtures in `tests/e2e/fixtures/` are **synthetic** reports generated with
`evaluation/synthetic.py` (`build_case`) — no real patient data.

## Docker

```bash
docker build -t healthlens-frontend --build-arg API_URL=http://api:8000 .
docker run -p 3000:3000 healthlens-frontend
```

Multi-stage (deps → build → non-root runtime with the standalone server). `API_URL` must be a
build argument (rewrites are compiled at build time); `next/font` needs network during the build.
