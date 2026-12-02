-- Family profiles belong to one signed-in account. Reports remain owned by that account,
-- while the composite foreign key prevents attaching a report to another account's member.
create table if not exists public.family_members (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  display_name text not null check (char_length(display_name) between 1 and 120),
  relationship text not null check (relationship in ('parent', 'partner', 'child', 'sibling', 'grandparent', 'other')),
  date_of_birth date check (date_of_birth is null or date_of_birth > date '1900-01-01'),
  sex text check (sex in ('female', 'male', 'intersex', 'prefer_not_to_say')),
  pregnancy_status text not null default 'unknown'
    check (pregnancy_status in ('pregnant', 'not_pregnant', 'unknown', 'not_applicable')),
  known_conditions text[] not null default '{}',
  is_archived boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint family_members_id_user_id_key unique (id, user_id)
);
create index if not exists family_members_user_active_idx on public.family_members (user_id, is_archived, display_name);
create trigger family_members_updated_at before update on public.family_members
  for each row execute function public.set_updated_at();

alter table public.reports add column if not exists family_member_id uuid;
alter table public.reports
  add constraint reports_family_member_owner_fk
  foreign key (family_member_id, user_id)
  references public.family_members (id, user_id)
  on delete restrict;
create index if not exists reports_user_family_created_idx
  on public.reports (user_id, family_member_id, created_at desc);

-- Identical report files can legitimately belong to different family members.
drop index if exists public.reports_user_sha_uidx;
create unique index if not exists reports_user_self_sha_uidx
  on public.reports (user_id, sha256)
  where family_member_id is null;
create unique index if not exists reports_user_family_sha_uidx
  on public.reports (user_id, family_member_id, sha256)
  where family_member_id is not null;
