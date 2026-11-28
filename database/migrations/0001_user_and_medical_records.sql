-- HealthLens AI — user data and medical records
-- Applies to both Supabase and local PostgreSQL (with the local auth shim).

create extension if not exists pgcrypto;
create extension if not exists citext;

-- Shared trigger to maintain updated_at.
create or replace function public.set_updated_at() returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------------------
-- User data
-- ---------------------------------------------------------------------------------------
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text check (char_length(display_name) <= 120),
  date_of_birth date check (date_of_birth > date '1900-01-01'),
  sex text check (sex in ('female', 'male', 'intersex', 'prefer_not_to_say')),
  pregnancy_status text not null default 'unknown'
    check (pregnancy_status in ('pregnant', 'not_pregnant', 'unknown', 'not_applicable')),
  known_conditions text[] not null default '{}',
  role text not null default 'user' check (role in ('user', 'admin', 'clinical_reviewer')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create trigger profiles_updated_at before update on public.profiles
  for each row execute function public.set_updated_at();

create table if not exists public.user_preferences (
  user_id uuid primary key references auth.users(id) on delete cascade,
  language text not null default 'en' check (language in ('en', 'hi')),
  theme text not null default 'system' check (theme in ('system', 'light', 'dark')),
  reduced_motion boolean not null default false,
  email_notifications boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create trigger user_preferences_updated_at before update on public.user_preferences
  for each row execute function public.set_updated_at();

-- Append-only consent history. The latest row per (user, consent_type) is authoritative.
create table if not exists public.consents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  consent_type text not null check (consent_type in (
    'terms_of_use', 'privacy_policy', 'medical_data_processing', 'ai_processing',
    'location_use', 'research_prototype_acknowledgement'
  )),
  version text not null,
  granted boolean not null,
  created_at timestamptz not null default now()
);
create index if not exists consents_user_type_idx on public.consents (user_id, consent_type, created_at desc);

-- ---------------------------------------------------------------------------------------
-- Medical records
-- ---------------------------------------------------------------------------------------
create table if not exists public.reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  display_name text not null check (char_length(display_name) between 1 and 200),
  storage_path text not null,
  mime_type text not null check (mime_type in ('application/pdf', 'image/jpeg', 'image/png')),
  file_size_bytes integer not null check (file_size_bytes > 0),
  sha256 text not null check (char_length(sha256) = 64),
  page_count integer check (page_count between 1 and 200),
  upload_source text not null default 'file' check (upload_source in ('file', 'camera', 'demo')),
  report_date date,
  report_type text check (report_type in (
    'cbc', 'lipid', 'glucose', 'lft', 'kft', 'thyroid', 'mixed', 'unsupported', 'unknown'
  )),
  lab_name text check (char_length(lab_name) <= 200),
  extraction_method text check (extraction_method in ('native_pdf', 'ocr', 'mixed')),
  status text not null default 'uploaded' check (status in (
    'uploaded', 'processing', 'requires_clarification', 'analyzed', 'failed'
  )),
  -- User-supplied context for this report (symptoms, whether results are current).
  context jsonb not null default '{}'::jsonb,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create unique index if not exists reports_user_sha_uidx on public.reports (user_id, sha256);
create index if not exists reports_user_created_idx on public.reports (user_id, created_at desc);
create index if not exists reports_user_type_idx on public.reports (user_id, report_type);
create trigger reports_updated_at before update on public.reports
  for each row execute function public.set_updated_at();

create table if not exists public.report_pages (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reports(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  page_number integer not null check (page_number >= 1),
  extraction_method text not null check (extraction_method in ('native_pdf', 'ocr')),
  ocr_engine text,
  width real,
  height real,
  rotation_applied integer not null default 0,
  deskew_angle real,
  mean_confidence real check (mean_confidence between 0 and 1),
  char_count integer not null default 0,
  quality_flags text[] not null default '{}',
  text_content text,
  created_at timestamptz not null default now(),
  unique (report_id, page_number)
);
create index if not exists report_pages_user_idx on public.report_pages (user_id);

create table if not exists public.extracted_test_results (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reports(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  page_number integer,
  row_index integer,
  analyte_code text,
  original_name text not null check (char_length(original_name) <= 200),
  normalized_name text,
  loinc_code text,
  category text,
  raw_value_text text not null check (char_length(raw_value_text) <= 100),
  value_numeric numeric,
  value_operator text check (value_operator in ('=', '<', '>', '<=', '>=')),
  qualitative_value text,
  unit_original text,
  unit_normalized text,
  value_normalized numeric,
  reference_range_text text,
  ref_low numeric,
  ref_high numeric,
  ref_low_normalized numeric,
  ref_high_normalized numeric,
  lab_flag text,
  specimen text,
  method text,
  bbox jsonb,
  extraction_confidence real check (extraction_confidence between 0 and 1),
  extraction_source text not null check (extraction_source in (
    'native_text', 'native_table', 'ocr_paddle', 'ocr_tesseract', 'calculated', 'user_confirmed'
  )),
  verification_status text not null default 'unverified' check (verification_status in (
    'verified', 'unverified', 'conflict', 'user_confirmed', 'excluded'
  )),
  verification_notes jsonb not null default '[]'::jsonb,
  ocr_suspicions jsonb not null default '[]'::jsonb,
  interpretation text check (interpretation in (
    'within_range', 'above_range', 'below_range', 'no_reference', 'not_numeric',
    'qualitative', 'unknown'
  )),
  is_calculated boolean not null default false,
  calculation jsonb,
  measured_at date,
  created_at timestamptz not null default now()
);
create index if not exists etr_report_idx on public.extracted_test_results (report_id);
create index if not exists etr_user_analyte_idx on public.extracted_test_results (user_id, analyte_code, measured_at);

create table if not exists public.report_analysis_jobs (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reports(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  status text not null default 'queued' check (status in (
    'queued', 'processing', 'requires_clarification', 'completed', 'failed', 'cancelled'
  )),
  current_stage text not null default 'validate',
  stages jsonb not null default '{}'::jsonb,
  stage_outputs jsonb not null default '{}'::jsonb,
  attempt integer not null default 0,
  idempotency_key text not null,
  orchestrator text not null default 'worker' check (orchestrator in ('worker', 'n8n')),
  workflow_version text,
  preliminary_urgency text,
  clarification_items jsonb not null default '[]'::jsonb,
  error_code text,
  error_message text,
  locked_by text,
  locked_at timestamptz,
  heartbeat_at timestamptz,
  next_attempt_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz
);
create unique index if not exists jobs_idempotency_uidx on public.report_analysis_jobs (idempotency_key);
-- At most one active job per report (duplicate-job prevention).
create unique index if not exists jobs_one_active_per_report_uidx on public.report_analysis_jobs (report_id)
  where status in ('queued', 'processing', 'requires_clarification');
create index if not exists jobs_claim_idx on public.report_analysis_jobs (status, next_attempt_at, created_at);
create index if not exists jobs_user_idx on public.report_analysis_jobs (user_id, created_at desc);
create trigger jobs_updated_at before update on public.report_analysis_jobs
  for each row execute function public.set_updated_at();

create table if not exists public.report_analyses (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reports(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid references public.report_analysis_jobs(id) on delete set null,
  version integer not null default 1,
  status text not null check (status in ('preliminary', 'completed', 'failed_safe')),
  urgency_level text not null check (urgency_level in (
    'lower_apparent_urgency', 'non_emergency_review', 'urgent_review',
    'potential_emergency', 'unable_to_assess'
  )),
  safety jsonb not null default '{}'::jsonb,
  interpretation jsonb,
  education jsonb,
  verification_report jsonb,
  report_type text,
  language text not null default 'en',
  generation_mode text check (generation_mode in ('llm', 'extractive')),
  provider text,
  model text,
  prompt_version text,
  rules_version text,
  knowledge_version text,
  embedding_model text,
  reranker_model text,
  is_demo boolean not null default false,
  requires_professional_review boolean not null default false,
  created_at timestamptz not null default now(),
  unique (report_id, version)
);
create index if not exists analyses_user_idx on public.report_analyses (user_id, created_at desc);
