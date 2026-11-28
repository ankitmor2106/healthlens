-- HealthLens AI — clinical safety rules, evaluations and system records

create table if not exists public.clinical_rules (
  id text primary key check (id ~ '^[a-z0-9_.-]{3,100}$'),
  name text not null,
  rule_type text not null check (rule_type in (
    'critical_value', 'urgent_value', 'review_value', 'symptom', 'context', 'report_age',
    'population'
  )),
  analyte_code text,
  active_version integer,
  created_at timestamptz not null default now()
);

create table if not exists public.clinical_rule_versions (
  id uuid primary key default gen_random_uuid(),
  rule_id text not null references public.clinical_rules(id) on delete cascade,
  version integer not null check (version >= 1),
  ruleset_version text not null,
  definition jsonb not null,
  source_reference text not null,
  population text not null,
  applicability text not null,
  review_status text not null check (review_status in (
    'synthetic_demonstration', 'pending_clinical_review', 'clinician_approved', 'retired'
  )),
  approved_by text,
  approved_at timestamptz,
  created_at timestamptz not null default now(),
  unique (rule_id, version),
  -- Clinician approval must be attributable.
  check (review_status <> 'clinician_approved' or (approved_by is not null and approved_at is not null))
);

create table if not exists public.clinical_rule_evaluations (
  id uuid primary key default gen_random_uuid(),
  job_id uuid references public.report_analysis_jobs(id) on delete cascade,
  report_id uuid not null references public.reports(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  rule_id text not null,
  rule_version integer not null,
  ruleset_version text not null,
  triggered boolean not null,
  urgency_level text,
  result_id uuid references public.extracted_test_results(id) on delete set null,
  inputs jsonb not null default '{}'::jsonb,
  explanation text,
  created_at timestamptz not null default now()
);
create index if not exists rule_evals_report_idx on public.clinical_rule_evaluations (report_id, created_at desc);

-- Audit events never contain medical content. user_id is nulled when an account is deleted
-- so that security-relevant history is retained without personal data.
create table if not exists public.audit_events (
  id bigint generated always as identity primary key,
  user_id uuid references auth.users(id) on delete set null,
  actor_type text not null check (actor_type in ('user', 'system', 'admin', 'n8n', 'worker')),
  event_type text not null,
  resource_type text,
  resource_id text,
  correlation_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists audit_events_user_idx on public.audit_events (user_id, created_at desc);
create index if not exists audit_events_type_idx on public.audit_events (event_type, created_at desc);

create table if not exists public.user_feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  analysis_id uuid references public.report_analyses(id) on delete set null,
  rating integer check (rating between 1 and 5),
  category text not null default 'general' check (category in (
    'general', 'accuracy', 'clarity', 'safety_concern', 'bug'
  )),
  comment text check (char_length(comment) <= 2000),
  created_at timestamptz not null default now()
);
create index if not exists feedback_user_idx on public.user_feedback (user_id);

-- Evaluation runs (sanitized metrics only; no patient data).
create table if not exists public.evaluation_runs (
  id uuid primary key default gen_random_uuid(),
  suite text not null,
  configuration jsonb not null default '{}'::jsonb,
  metrics jsonb not null default '{}'::jsonb,
  notes text,
  created_at timestamptz not null default now()
);
