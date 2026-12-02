-- User-owned membership previews and self-managed care workflows.
-- Premium features are stored as requests/plans; this schema does not imply a paid
-- subscription, a confirmed appointment, or clinician access to patient records.

create table if not exists public.user_memberships (
  user_id uuid primary key references auth.users(id) on delete cascade,
  tier text not null default 'free' check (tier in ('free', 'premium', 'personal')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.care_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  family_member_id uuid,
  request_type text not null check (request_type in ('consultation', 'personal_care')),
  provider_type text check (provider_type in ('physician', 'dietitian')),
  visit_mode text check (visit_mode in ('video', 'in_person')),
  preferred_at timestamptz,
  note text check (note is null or char_length(note) <= 1000),
  status text not null default 'requested' check (status in ('requested', 'cancelled')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint care_requests_family_owner_fk foreign key (family_member_id, user_id)
    references public.family_members(id, user_id) on delete restrict,
  constraint care_requests_shape check (
    (request_type = 'consultation' and provider_type is not null and visit_mode is not null and preferred_at is not null)
    or (request_type = 'personal_care' and provider_type is null and visit_mode is null and preferred_at is null)
  )
);
create index if not exists care_requests_user_created_idx on public.care_requests(user_id, created_at desc);

create table if not exists public.care_plans (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  family_member_id uuid,
  title text not null check (char_length(title) between 1 and 100),
  focus text not null check (char_length(focus) between 1 and 300),
  daily_calorie_target integer check (daily_calorie_target is null or daily_calorie_target between 800 and 6000),
  note text check (note is null or char_length(note) <= 2000),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint care_plans_family_owner_fk foreign key (family_member_id, user_id)
    references public.family_members(id, user_id) on delete restrict
);
create unique index if not exists care_plans_user_self_uidx on public.care_plans(user_id) where family_member_id is null;
create unique index if not exists care_plans_user_family_uidx on public.care_plans(user_id, family_member_id) where family_member_id is not null;

create table if not exists public.wellness_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  family_member_id uuid,
  log_date date not null,
  steps integer check (steps is null or steps between 0 and 100000),
  sleep_minutes integer check (sleep_minutes is null or sleep_minutes between 0 and 1440),
  water_ml integer check (water_ml is null or water_ml between 0 and 10000),
  mood integer check (mood is null or mood between 1 and 5),
  note text check (note is null or char_length(note) <= 500),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint wellness_logs_family_owner_fk foreign key (family_member_id, user_id)
    references public.family_members(id, user_id) on delete restrict
);
create unique index if not exists wellness_logs_user_self_date_uidx
  on public.wellness_logs(user_id, log_date) where family_member_id is null;
create unique index if not exists wellness_logs_user_family_date_uidx
  on public.wellness_logs(user_id, family_member_id, log_date) where family_member_id is not null;
create index if not exists wellness_logs_user_date_idx on public.wellness_logs(user_id, log_date desc);

drop trigger if exists user_memberships_updated_at on public.user_memberships;
create trigger user_memberships_updated_at before update on public.user_memberships
  for each row execute function public.set_updated_at();
drop trigger if exists care_requests_updated_at on public.care_requests;
create trigger care_requests_updated_at before update on public.care_requests
  for each row execute function public.set_updated_at();
drop trigger if exists care_plans_updated_at on public.care_plans;
create trigger care_plans_updated_at before update on public.care_plans
  for each row execute function public.set_updated_at();
drop trigger if exists wellness_logs_updated_at on public.wellness_logs;
create trigger wellness_logs_updated_at before update on public.wellness_logs
  for each row execute function public.set_updated_at();

