# System Architecture — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Architecture Style:** Modular Monolith (single monorepo, strict internal domain boundaries)

## Implemented Architecture (Phase 1)
- **Frontend (`frontend/`):** Next.js `16.5` (App Router, Turbopack, standalone output), React `19`, TypeScript strict mode, Tailwind CSS `4.3`, `next-intl` (`fr`, `en`, `ar`, `ary` with `src/proxy.ts` locale middleware and automatic RTL mirroring), Recharts RTL-aware visualizations.
- **Backend (`backend/`):** FastAPI `0.168`, Pydantic `2.14`, SQLAlchemy `2.1` async (`asyncpg`), Alembic `1.20`, `pwdlib[argon2]`, `pyotp`.
  - Centralized configuration (`app/core/config.py`) with production security invariants.
  - Structured JSON logging (`app/core/logging.py`) with recursive secret redaction and `X-Request-ID` propagation.
  - RFC 7807 Problem Details exception handlers (`app/core/errors.py`) suppressing stack traces from client responses.
  - OWASP security headers and request payload size limit middleware (`app/core/middleware.py`).
  - Transaction-scoped PostgreSQL RLS session manager (`app/database/session.py`).
- **Infrastructure (`infrastructure/docker/`, `docker-compose.yml`):**
  - PostgreSQL `18-alpine` initialized via `01_init_roles.sh` with separated `db_migrator` and non-superuser `app_runtime` (`NOBYPASSRLS`) roles.
  - Valkey `8-alpine` (BSD-3-Clause drop-in Redis protocol replacement) for upcoming rate-limiting, session caching, and async worker queues.
  - Optional MinIO profile for local S3-compatible private file storage.
  - Non-root, minimal multi-stage production Dockerfiles with `read_only: true` and `no-new-privileges:true`.

## Four-Layer Multi-Tenant Isolation Model (Enforced Starting Phase 2)
1. Verified session bound to active `organization_memberships`.
2. Backend granular `resource.action` permission and branch-scope authorization.
3. PostgreSQL `FORCE ROW LEVEL SECURITY` scoped via transaction-local `set_config('app.current_org_id', :org_id, true)`.
4. Private tenant-prefixed object storage with short-lived signed URLs and caller-inherited AI tool security principals.
