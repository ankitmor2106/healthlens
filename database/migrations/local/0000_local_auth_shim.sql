-- HealthLens AI — LOCAL DEVELOPMENT ONLY
-- Emulates the parts of Supabase that the application schema depends on so that the
-- identical migrations and Row Level Security policies run against a plain PostgreSQL
-- server. NEVER apply this file to a Supabase project: Supabase manages the `auth`
-- schema, roles and `auth.uid()` itself.

create schema if not exists auth;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'service_role') then
    create role service_role nologin noinherit bypassrls;
  end if;
end
$$;

create extension if not exists citext;
create extension if not exists pgcrypto;

-- Minimal user table compatible with the columns Supabase exposes in auth.users.
create table if not exists auth.users (
  id uuid primary key default gen_random_uuid(),
  email citext unique not null,
  encrypted_password text,
  email_confirmed_at timestamptz,
  raw_app_meta_data jsonb not null default '{}'::jsonb,
  raw_user_meta_data jsonb not null default '{}'::jsonb,
  failed_login_attempts integer not null default 0,
  locked_until timestamptz,
  last_sign_in_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- One-time tokens for the local auth provider (email verification, password reset,
-- refresh tokens). Only SHA-256 hashes of tokens are stored.
create table if not exists auth.local_tokens (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  purpose text not null check (purpose in ('verify_email', 'reset_password', 'refresh')),
  token_hash text not null unique,
  expires_at timestamptz not null,
  used_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists local_tokens_user_idx on auth.local_tokens (user_id, purpose);

-- Same semantics as Supabase: reads the `sub` claim of the JWT for the current request.
create or replace function auth.uid() returns uuid
language sql stable
as $$
  select nullif(
    coalesce(
      current_setting('request.jwt.claim.sub', true),
      (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')
    ),
    ''
  )::uuid
$$;

create or replace function auth.role() returns text
language sql stable
as $$
  select coalesce(
    current_setting('request.jwt.claim.role', true),
    (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'role')
  )
$$;

grant usage on schema auth to authenticated, anon, service_role;
grant execute on function auth.uid() to authenticated, anon, service_role;
grant execute on function auth.role() to authenticated, anon, service_role;
-- The application connects as the database owner; allow it to assume the API roles.
do $$
begin
  execute format('grant authenticated, anon, service_role to %I', current_user);
exception when others then
  raise notice 'role grant skipped: %', sqlerrm;
end
$$;
