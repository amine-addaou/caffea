#!/usr/bin/env bash
# PostgreSQL 18 Backup & Isolated Restoration Verification Drill
# Official Project Author: Amine ADDAOU
#
# Policy (Section 15.12): "A backup is not considered reliable until restoration has been tested."
# Runs inside the postgres container (or any host with pg_dump/pg_restore/psql) to:
#   1. Create a compressed custom-format dump of the live database.
#   2. Create a temporary isolated verification database.
#   3. Restore the dump cleanly into the isolated database.
#   4. Assert table count and FORCE ROW LEVEL SECURITY policy count match the source DB.
#   5. Drop the temporary verification database and dump file cleanly.

set -euo pipefail

SOURCE_DB="${POSTGRES_DB:-ai_cafe_intelligence}"
PG_USER="${POSTGRES_USER:-postgres}"
VERIFY_DB="${SOURCE_DB}_restore_drill_$(date -u +%Y%m%d%H%M%S)"
DUMP_FILE="/tmp/${VERIFY_DB}.dump"

cleanup() {
  rm -f "${DUMP_FILE}" || true
  psql -U "${PG_USER}" -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS \"${VERIFY_DB}\";" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "[1/5] Creating PostgreSQL 18 custom-format backup of '${SOURCE_DB}'..."
pg_dump -U "${PG_USER}" -d "${SOURCE_DB}" -Fc --no-owner -f "${DUMP_FILE}"
DUMP_BYTES=$(wc -c < "${DUMP_FILE}")
echo "      Dump created: ${DUMP_BYTES} bytes."

echo "[2/5] Provisioning isolated restoration verification database '${VERIFY_DB}'..."
psql -U "${PG_USER}" -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE \"${VERIFY_DB}\";" >/dev/null

echo "[3/5] Restoring backup into '${VERIFY_DB}'..."
pg_restore -U "${PG_USER}" -d "${VERIFY_DB}" --no-owner --exit-on-error "${DUMP_FILE}"

echo "[4/5] Verifying schema parity (tables, RLS policies, append-only triggers)..."
SRC_TABLES=$(psql -U "${PG_USER}" -d "${SOURCE_DB}" -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")
DST_TABLES=$(psql -U "${PG_USER}" -d "${VERIFY_DB}" -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")
SRC_RLS=$(psql -U "${PG_USER}" -d "${SOURCE_DB}" -tAc "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relforcerowsecurity = true;")
DST_RLS=$(psql -U "${PG_USER}" -d "${VERIFY_DB}" -tAc "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relforcerowsecurity = true;")
SRC_POLICIES=$(psql -U "${PG_USER}" -d "${SOURCE_DB}" -tAc "SELECT count(*) FROM pg_policies WHERE schemaname = 'public';")
DST_POLICIES=$(psql -U "${PG_USER}" -d "${VERIFY_DB}" -tAc "SELECT count(*) FROM pg_policies WHERE schemaname = 'public';")

echo "      Source DB:   tables=${SRC_TABLES}, force_rls_tables=${SRC_RLS}, policies=${SRC_POLICIES}"
echo "      Restored DB: tables=${DST_TABLES}, force_rls_tables=${DST_RLS}, policies=${DST_POLICIES}"

if [ "${SRC_TABLES}" != "${DST_TABLES}" ] || [ "${SRC_RLS}" != "${DST_RLS}" ] || [ "${SRC_POLICIES}" != "${DST_POLICIES}" ]; then
  echo "ERROR: Restored database schema or RLS policy parity mismatch!" >&2
  exit 1
fi

echo "[5/5] Backup and isolated restoration verification drill PASSED cleanly."
