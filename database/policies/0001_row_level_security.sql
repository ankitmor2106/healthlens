-- HealthLens AI — Row Level Security policies (idempotent; re-applied on every migrate)
--
-- Every user-owned table is restricted to rows where user_id = auth.uid().
-- Knowledge-base, clinical-rule and system tables have RLS enabled with NO policies for
-- the `authenticated`/`anon` roles, so only the backend's privileged connection (service
-- role / table owner) can read or write them. Administrative access is mediated by the
-- backend and never grants access to patient records.

grant usage on schema public to authenticated, anon;

do $$
declare
  t text;
  owned_tables text[] := array[
    'user_preferences', 'consents', 'family_members', 'reports', 'report_pages', 'extracted_test_results',
    'report_analysis_jobs', 'report_analyses', 'analysis_findings', 'analysis_citations',
    'clinical_rule_evaluations', 'user_feedback', 'user_memberships', 'care_requests', 'care_plans', 'wellness_logs'
  ];
begin
  foreach t in array owned_tables loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists %I on public.%I', t || '_owner_select', t);
    execute format('drop policy if exists %I on public.%I', t || '_owner_insert', t);
    execute format('drop policy if exists %I on public.%I', t || '_owner_update', t);
    execute format('drop policy if exists %I on public.%I', t || '_owner_delete', t);
    execute format(
      'create policy %I on public.%I for select to authenticated using (user_id = auth.uid())',
      t || '_owner_select', t);
    execute format(
      'create policy %I on public.%I for insert to authenticated with check (user_id = auth.uid())',
      t || '_owner_insert', t);
    execute format(
      'create policy %I on public.%I for update to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid())',
      t || '_owner_update', t);
    execute format(
      'create policy %I on public.%I for delete to authenticated using (user_id = auth.uid())',
      t || '_owner_delete', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('revoke all on public.%I from anon', t);
  end loop;
end
$$;

-- Consents are append-only for users: no update/delete through the API role.
drop policy if exists consents_owner_update on public.consents;
drop policy if exists consents_owner_delete on public.consents;
revoke update, delete on public.consents from authenticated;

-- Profiles use `id` as the owner column. Users may not change their own role.
alter table public.profiles enable row level security;
drop policy if exists profiles_owner_select on public.profiles;
drop policy if exists profiles_owner_insert on public.profiles;
drop policy if exists profiles_owner_update on public.profiles;
drop policy if exists profiles_owner_delete on public.profiles;
create policy profiles_owner_select on public.profiles for select to authenticated using (id = auth.uid());
create policy profiles_owner_insert on public.profiles for insert to authenticated
  with check (id = auth.uid() and role = 'user');
create policy profiles_owner_update on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());
create policy profiles_owner_delete on public.profiles for delete to authenticated using (id = auth.uid());
grant select, insert, delete on public.profiles to authenticated;
grant update (display_name, date_of_birth, sex, pregnancy_status, known_conditions) on public.profiles to authenticated;
revoke all on public.profiles from anon;

-- Restricted tables: RLS on, no user policies.
do $$
declare
  t text;
  restricted text[] := array[
    'medical_sources', 'medical_documents', 'medical_document_chunks', 'medical_embeddings',
    'knowledge_ingestion_jobs', 'knowledge_review_records', 'clinical_rules',
    'clinical_rule_versions', 'audit_events', 'evaluation_runs'
  ];
begin
  foreach t in array restricted loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
  end loop;
end
$$;
