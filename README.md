# AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phase 2 — Security, Identity, Multi-Tenancy & Onboarding (Verified on Live PostgreSQL 18)  
**Platform Type:** Intelligent, modular, multi-tenant SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can use the full core operating platform without purchasing cameras, AI edge hardware, or specialized equipment. Computer vision and external integrations are strictly optional modules.

---

## Current Implementation Status (Phases 1–2)

### Implemented in Phase 1 & Phase 2
- **Monorepo & Container Infrastructure:** Git repository, `.env.example` (placeholders only), `docker-compose.yml` (PostgreSQL 18, Valkey 8, optional MinIO storage, `dev` Linux backend runner, and non-root `read_only` `app` profiles), and PostgreSQL least-privilege role bootstrap (`db_migrator` + `app_runtime` with `NOSUPERUSER`, `NOBYPASSRLS`, `app_current_org_id()`, `app_current_user_id()`, and `prevent_audit_mutation()`).
- **Security, Identity, Multi-Tenancy & PostgreSQL RLS (`backend/`):**
  - Alembic migration `20261225_0001` creating 11 core tables (`users`, `auth_tokens`, `sessions`, `organizations`, `branches`, `permissions`, `roles`, `role_permissions`, `organization_memberships`, `membership_branches`, `audit_logs`), seeding 37 granular permissions, enforcing `FORCE ROW LEVEL SECURITY` on all tenant tables, restricting `app_runtime` to `SELECT, INSERT` on `audit_logs`, and attaching `trg_audit_logs_immutable`.
  - Complete authentication API (`/api/v1/auth/*`): Argon2id (`pwdlib[argon2]`), single-use email verification, login lockout & Valkey sliding-window rate limiting, `HttpOnly` server-side revocable sessions + double-submit `X-CSRF-Token`, encrypted TOTP MFA + 8 single-use recovery codes, step-up re-authentication, password recovery revoking all prior sessions, and multi-org switching.
  - Organizations, zero-camera equipment onboarding questionnaire, branches, 9 seeded system roles, granular backend RBAC guards, and append-only audit trail API.
  - Automated `ruff`, `mypy --strict` (40 files), `bandit`, and live PostgreSQL 18 adversarial cross-tenant RLS + RBAC `pytest` suite.
- **Multilingual Frontend & Luxury Editorial Design System (`frontend/`):**
  - Next.js 16.5 + React 19 + TypeScript strict + Tailwind CSS 4.3 + `next-intl` (`fr`, `en`, `ar`, `ary` Moroccan Darija with native RTL mirroring).
  - Editorial 3-chapter landing showcase, `/register`, `/login` (with TOTP MFA & password recovery), 4-step `/onboarding` wizard (every equipment item defaults to *"I don't have this equipment"*), authenticated live `/dashboard` (org switcher, branch creator, MFA setup, live RLS audit trail), `/design-system`, and Vitest unit tests.
- **CI Pipeline (`.github/workflows/ci.yml`):** Automated Alembic migration + live PostgreSQL 18 RLS pytest, `mypy --strict`, `ruff`, `bandit`, frontend lint/typecheck/Vitest/Next.js standalone build, and Gitleaks secret scanning.

### Planned Milestones (Not Yet Implemented)
- **Phase 3 (Next):** Employee profiles, photo uploads, signed single-use invitations, suspension, termination, and mandatory-justification employee removal with immediate session revocation & immutable removal audit history.
- **Phases 4–12:** Café operations (digital menu, QR ordering, tables, reservations), inventory/suppliers/procurement, workforce/equipment maintenance, BI analytics, AI Gateway & specialized agents, Automation Engine, customer intelligence, optional Smart Vision (Apache-2.0 stack + CNDP review), and commercial billing/production launch.

---

## Local Development Quickstart

### Prerequisites
- Node.js `26 LTS` + `pnpm 12+`
- Python `3.12+` (verified on Python `3.14.3`) + `uv`
- Docker Desktop (running) for PostgreSQL 18 and Valkey 8

### 1. Environment Variables
```bash
cp .env.example .env
# Replace every CHANGE_ME_* value with strong local values. Never commit .env.
```

### 2. Start PostgreSQL 18 & Valkey 8
```bash
docker compose up -d postgres valkey
```

### 3. Run Backend API (`http://localhost:8000`)
```bash
cd backend
python -m venv .venv
uv sync --active --python-preference only-system
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

### 4. Run Frontend App (`http://localhost:3000`)
```bash
cd frontend
pnpm install
pnpm dev
```

Visit:
- Editorial Landing: `http://localhost:3000/fr` (also `/en`, `/ar`, `/ary`)
- Owner Intelligence Center (Phase 1 Preview Shell): `http://localhost:3000/fr/dashboard`
- Design System Gallery: `http://localhost:3000/fr/design-system`
- Backend Health & OpenAPI: `http://localhost:8000/api/v1/health/live` · `http://localhost:8000/api/docs`

---

## Documentation Index

All living engineering documents are maintained in [`docs/`](./docs/):

- [PROJECT_SPECIFICATION.md](./docs/PROJECT_SPECIFICATION.md)
- [ARCHITECTURE.md](./docs/ARCHITECTURE.md)
- [DATABASE_DESIGN.md](./docs/DATABASE_DESIGN.md)
- [SECURITY.md](./docs/SECURITY.md) & [THREAT_MODEL.md](./docs/THREAT_MODEL.md)
- [API_DOCUMENTATION.md](./docs/API_DOCUMENTATION.md)
- [AI_MODELS.md](./docs/AI_MODELS.md) & [AI_AGENT_DESIGN.md](./docs/AI_AGENT_DESIGN.md)
- [COMPUTER_VISION.md](./docs/COMPUTER_VISION.md)
- [DEPLOYMENT.md](./docs/DEPLOYMENT.md) & [BACKUP_AND_RECOVERY.md](./docs/BACKUP_AND_RECOVERY.md)
- [PRIVACY_AND_DATA_RETENTION.md](./docs/PRIVACY_AND_DATA_RETENTION.md)
- [TESTING_STRATEGY.md](./docs/TESTING_STRATEGY.md)
- [DEVELOPMENT_ROADMAP.md](./docs/DEVELOPMENT_ROADMAP.md), [PROGRESS.md](./docs/PROGRESS.md), [DECISIONS.md](./docs/DECISIONS.md), [KNOWN_LIMITATIONS.md](./docs/KNOWN_LIMITATIONS.md), [COST_ESTIMATION.md](./docs/COST_ESTIMATION.md)
