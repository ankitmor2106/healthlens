-- HealthLens AI — medical knowledge base and hybrid retrieval index

create extension if not exists vector;

create table if not exists public.medical_sources (
  id text primary key check (id ~ '^[a-z0-9_]{3,64}$'),
  name text not null,
  organization text not null,
  base_url text,
  source_type text not null check (source_type in ('api', 'web_page', 'manual_document')),
  license text not null,
  reuse_terms text not null,
  authority_tier integer not null check (authority_tier between 1 and 6),
  evidence_category text not null check (evidence_category in (
    'guideline', 'local_protocol', 'systematic_review', 'clinical_reference',
    'individual_study', 'patient_education'
  )),
  jurisdiction text not null default 'global',
  enabled boolean not null default false,
  registry_version text not null,
  config jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create trigger medical_sources_updated_at before update on public.medical_sources
  for each row execute function public.set_updated_at();

create table if not exists public.knowledge_ingestion_jobs (
  id uuid primary key default gen_random_uuid(),
  source_id text references public.medical_sources(id) on delete set null,
  trigger text not null check (trigger in ('cli', 'n8n', 'schedule', 'api', 'seed')),
  mode text not null default 'ingest' check (mode in ('ingest', 'update_check', 'seed')),
  status text not null default 'running' check (status in ('running', 'completed', 'failed', 'partial')),
  stats jsonb not null default '{}'::jsonb,
  review_report jsonb,
  error_message text,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

create table if not exists public.medical_documents (
  id uuid primary key default gen_random_uuid(),
  source_id text not null references public.medical_sources(id) on delete restrict,
  external_id text not null,
  title text not null,
  source_url text not null,
  publication_date date,
  last_reviewed_date date,
  guideline_version text,
  specialty text,
  associated_tests text[] not null default '{}',
  population text not null default 'general_adult',
  jurisdiction text not null default 'global',
  evidence_category text not null,
  authority_tier integer not null check (authority_tier between 1 and 6),
  license text not null,
  review_status text not null default 'staged' check (review_status in (
    'staged', 'source_verified', 'clinician_approved', 'rejected'
  )),
  status text not null default 'staged' check (status in ('staged', 'active', 'archived')),
  content_hash text not null,
  version integer not null default 1,
  supersedes_id uuid references public.medical_documents(id) on delete set null,
  language text not null default 'en',
  retrieved_at timestamptz not null,
  ingested_at timestamptz not null default now(),
  ingestion_job_id uuid references public.knowledge_ingestion_jobs(id) on delete set null,
  raw_metadata jsonb not null default '{}'::jsonb,
  unique (source_id, external_id, content_hash)
);
-- Only one active version per source document (idempotent publication).
create unique index if not exists medical_documents_one_active_uidx
  on public.medical_documents (source_id, external_id) where status = 'active';
create index if not exists medical_documents_status_idx on public.medical_documents (status, review_status);
create index if not exists medical_documents_tests_idx on public.medical_documents using gin (associated_tests);

create table if not exists public.medical_document_chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.medical_documents(id) on delete cascade,
  chunk_index integer not null,
  section_heading text,
  page_number integer,
  content text not null,
  token_count integer not null,
  associated_tests text[] not null default '{}',
  content_hash text not null,
  fts tsvector generated always as (
    setweight(to_tsvector('english', coalesce(section_heading, '')), 'A') ||
    setweight(to_tsvector('english', content), 'B')
  ) stored,
  created_at timestamptz not null default now(),
  unique (document_id, chunk_index)
);
create index if not exists chunks_fts_idx on public.medical_document_chunks using gin (fts);
create index if not exists chunks_tests_idx on public.medical_document_chunks using gin (associated_tests);

-- Embeddings are stored per model so models can be evaluated and swapped without
-- re-ingesting documents. The column has no fixed dimension; per-model HNSW expression
-- indexes are created by the ingestion pipeline (see app/medical_rag/store.py).
create table if not exists public.medical_embeddings (
  id uuid primary key default gen_random_uuid(),
  chunk_id uuid not null references public.medical_document_chunks(id) on delete cascade,
  model_name text not null,
  model_version text not null,
  dimensions integer not null check (dimensions between 8 and 4096),
  embedding vector not null,
  created_at timestamptz not null default now(),
  unique (chunk_id, model_name)
);
create index if not exists embeddings_model_idx on public.medical_embeddings (model_name);

create table if not exists public.knowledge_review_records (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.medical_documents(id) on delete cascade,
  reviewer_user_id uuid references auth.users(id) on delete set null,
  reviewer_label text not null,
  review_type text not null check (review_type in ('automated_provenance', 'editorial', 'clinical')),
  decision text not null check (decision in ('approved', 'rejected', 'needs_changes')),
  notes text,
  created_at timestamptz not null default now()
);
create index if not exists review_records_doc_idx on public.knowledge_review_records (document_id, created_at desc);

-- Report analyses cite chunks; citations survive chunk archival (set null) because the
-- citation row stores its own copy of the source title, URL and excerpt.
create table if not exists public.analysis_findings (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.report_analyses(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  result_id uuid references public.extracted_test_results(id) on delete set null,
  analyte_code text,
  finding_type text not null check (finding_type in (
    'abnormal_value', 'critical_value', 'pattern', 'calculated', 'inconsistency',
    'missing_information', 'unverified_value', 'within_range'
  )),
  title text not null,
  explanation text,
  evidence_status text not null default 'not_required' check (evidence_status in (
    'supported', 'insufficient', 'not_required'
  )),
  display_order integer not null default 0,
  created_at timestamptz not null default now()
);
create index if not exists findings_analysis_idx on public.analysis_findings (analysis_id);

create table if not exists public.analysis_citations (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references public.report_analyses(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  evidence_key text not null,
  chunk_id uuid references public.medical_document_chunks(id) on delete set null,
  document_id uuid references public.medical_documents(id) on delete set null,
  source_organization text not null,
  title text not null,
  url text not null,
  excerpt text not null,
  review_status text not null,
  evidence_category text,
  retrieval_rank integer,
  rerank_score real,
  created_at timestamptz not null default now()
);
create index if not exists citations_analysis_idx on public.analysis_citations (analysis_id);
