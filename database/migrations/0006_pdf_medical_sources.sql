-- Permit curated official PDF workflows as a medical knowledge source.
alter table public.medical_sources
  drop constraint if exists medical_sources_source_type_check;

alter table public.medical_sources
  add constraint medical_sources_source_type_check
  check (source_type in ('api', 'web_page', 'manual_document', 'pdf_documents'));
