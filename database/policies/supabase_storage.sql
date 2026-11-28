-- HealthLens AI — Supabase Storage configuration (SUPABASE ONLY; skipped for local Postgres)
--
-- Creates a PRIVATE bucket for medical reports. Objects are stored under
-- `<user_id>/<report_id>/<random>.<ext>`. The backend uploads with the service role and
-- issues short-lived signed URLs; these policies additionally ensure that a browser holding
-- a user JWT can only ever touch objects inside its own folder.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('medical-reports', 'medical-reports', false, 10485760,
        array['application/pdf', 'image/jpeg', 'image/png'])
on conflict (id) do update set public = false,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "medical_reports_owner_read" on storage.objects;
drop policy if exists "medical_reports_owner_insert" on storage.objects;
drop policy if exists "medical_reports_owner_delete" on storage.objects;

create policy "medical_reports_owner_read" on storage.objects for select to authenticated
  using (bucket_id = 'medical-reports' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "medical_reports_owner_insert" on storage.objects for insert to authenticated
  with check (bucket_id = 'medical-reports' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "medical_reports_owner_delete" on storage.objects for delete to authenticated
  using (bucket_id = 'medical-reports' and (storage.foldername(name))[1] = auth.uid()::text);
