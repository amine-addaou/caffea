#!/usr/bin/env bash
set -euo pipefail

# Bootstrap least-privilege PostgreSQL roles and RLS helper functions.
# Executed automatically by the official postgres:18-alpine entrypoint on first init.

MIGRATOR_USER="${POSTGRES_MIGRATOR_USER:-db_migrator}"
MIGRATOR_PASS="${POSTGRES_MIGRATOR_PASSWORD:?POSTGRES_MIGRATOR_PASSWORD is required}"
APP_USER="${POSTGRES_APP_USER:-app_runtime}"
APP_PASS="${POSTGRES_APP_PASSWORD:?POSTGRES_APP_PASSWORD is required}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=migrator_user="$MIGRATOR_USER" \
  --set=migrator_pass="$MIGRATOR_PASS" \
  --set=app_user="$APP_USER" \
  --set=app_pass="$APP_PASS" <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Dedicated migration role (owns schema objects, never bypasses RLS unless explicitly granted)
SELECT format(
  'CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS',
  :'migrator_user',
  :'migrator_pass'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'migrator_user') \gexec

-- 2. Dedicated application runtime role (strictly NO superuser and NO bypassrls)
SELECT format(
  'CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS',
  :'app_user',
  :'app_pass'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec

-- 3. Schema privileges: migrator can create tables; runtime can only query/modify permitted rows
SELECT format('GRANT CONNECT ON DATABASE %I TO %I, %I', current_database(), :'migrator_user', :'app_user') \gexec
SELECT format('GRANT USAGE, CREATE ON SCHEMA public TO %I', :'migrator_user') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'app_user') \gexec

-- Default privileges for future tables created by migrator
SELECT format(
  'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I',
  :'migrator_user',
  :'app_user'
) \gexec

SELECT format(
  'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO %I',
  :'migrator_user',
  :'app_user'
) \gexec

-- 4. RLS session-context helper functions (safe NULL on empty/unset transaction parameter)
CREATE OR REPLACE FUNCTION public.app_current_org_id()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
  SELECT NULLIF(current_setting('app.current_org_id', true), '')::uuid;
$$;

CREATE OR REPLACE FUNCTION public.app_current_user_id()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
  SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
$$;

-- 5. Reusable trigger function protecting append-only audit tables from modification
CREATE OR REPLACE FUNCTION public.prevent_audit_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'Append-only audit table % cannot be modified or deleted', TG_TABLE_NAME
    USING ERRCODE = '42501';
END;
$$;
EOSQL
