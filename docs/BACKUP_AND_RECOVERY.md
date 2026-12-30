# Backup, Recovery & Incident Response — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Verified Locally on PostgreSQL 18 (`scripts/verify_backup_restore.sh` passed with 58/58 tables, 53/53 `FORCE RLS` tables, 64/64 policies). Neon point-in-time restore to an isolated branch tested on production data on 2026-12-30 (see below).

## Verified Restoration Drill (`scripts/verify_backup_restore.sh`)
- **Procedure:** Runs `pg_dump -Fc` -> creates isolated temporary database -> executes `pg_restore --exit-on-error` -> asserts exact parity on public table count (`58`), `FORCE ROW LEVEL SECURITY` table count (`53`), and RLS policy count (`64`) -> cleanly drops the verification database and dump artifact.
- **Latest Execution Result (December 2026):** Passed cleanly (973,669-byte dump restored with zero errors and 100% RLS policy parity).

## Neon Cloud Restoration Drill — 2026-12-30: Passed
Run by Amine ADDAOU on the production Neon project (PostgreSQL 18, AWS `eu-central-1`), with `SELECT` queries only on production.

| Item | Result |
| --- | --- |
| Test window | 18:14:27 to 18:20:42 UTC |
| Restore point | 17:10 UTC, about 1 h 04 before the branch was created |
| Available restore window | 6 hours (Neon Free) |
| Test branch | `restore-test-20261230`, created from `main`, 24 h expiration |
| Branch creation by Neon | 2.13 s |
| From "Create" to the first successful query | 77.95 s |
| Production health afterwards | `200`, `role=app_runtime`, `rls_enforced=true` |
| Cleanup | Test branch deleted, `main` intact |

| Check | Production | Restored branch |
| --- | --- | --- |
| Public tables | 61 | 61 |
| `FORCE RLS` tables | 56 | 56 |
| RLS policies | 73 | 73 |
| `alembic_version` | `20261228_0017` | `20261228_0017` |
| `organizations` rows | 5 | 5 |
| `users` rows | 6 | 6 |
| `orders` rows | 0 | 0 |
| `inventory_items` rows | 0 | 0 |
| `camera_devices` rows | 8 | 8 |

Rows were counted as `neondb_owner` with `rolbypassrls = true` on both branches, so RLS did not hide any row.

**Not proven by this drill:**
- **Recovery of deleted data:** the five compared tables had not changed since the restore point, and `orders` and `inventory_items` were empty.
- **Full service recovery:** the application was not connected to the restored branch, so the 2-hour RTO is not measured end to end.
- **Data loss noticed late:** after 6 hours, this Neon plan can no longer restore the earlier state.

**Before the first pilot café:** choose a longer restore window or a scheduled external backup, then repeat the drill with deleted fictitious rows.

## Backup Policy (Staging & Production)
- **Database:** Automated daily encrypted full backups + continuous Point-in-Time Recovery (PITR) WAL archiving on Managed PostgreSQL 18.
- **Object Storage:** Private bucket versioning & lifecycle retention policies for invoices and audit attachments.
- **Reliability Principle:** *No backup is considered reliable until a clean restoration drill into an isolated database has been executed and verified.*

## Recovery Objectives (Initial Commercial Baseline)
- **RPO (Recovery Point Objective):** ≤ 15 minutes (PITR).
- **RTO (Recovery Time Objective):** ≤ 2 hours for full service restoration.

## Incident Response Runbook Outline
1. **Contain:** Revoke compromised sessions/tokens, rotate `SECRET_KEY` / DB / third-party API credentials, isolate affected tenant or integration.
2. **Investigate:** Correlate `X-Request-ID`, immutable `audit_logs`, and structured JSON logs (never altering audit history).
3. **Notify & Remediate:** Communicate transparently to affected café owners and applicable authorities (including CNDP where legally required), deploy tested fix, record post-mortem.
