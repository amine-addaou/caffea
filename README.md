# AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phase 1 — Foundation & Design System  
**Platform Type:** Intelligent, modular, multi-tenant SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can use the full core operating platform without purchasing cameras, AI edge hardware, or specialized equipment. Computer vision and external integrations are strictly optional modules.

---

## Current Implementation Status (Phase 1)

### Implemented in Phase 1
- **Monorepo & Container Infrastructure:** Git repository, `.env.example` (placeholders only), `docker-compose.yml` (PostgreSQL 18, Valkey 8, optional MinIO storage, read-only non-root app profiles), multi-stage Dockerfiles, and PostgreSQL least-privilege role bootstrap (`db_migrator` + `app_runtime` with `NOSUPERUSER`, `NOBYPASSRLS`, `app_current_org_id()`, and `prevent_audit_mutation()` trigger).
- **Backend Foundation (`backend/`):** FastAPI modular monolith with centralized typed `Settings` (strict staging/production security invariants), structured JSON logging with automatic secret redaction, RFC 7807 Problem Details error handling, OWASP security response headers, payload size guard, Argon2id (`pwdlib[argon2]`) & TOTP MFA (`pyotp`) security primitives, async SQLAlchemy 2.1 + transaction-scoped PostgreSQL RLS session helper, Alembic async configuration, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/meta`, and automated `pytest` + `ruff` + `bandit` checks.
- **Frontend Foundation & Premium Design System (`frontend/`):** Next.js 16 (App Router, Turbopack, standalone output), React 19, TypeScript strict mode, Tailwind CSS v4, native 4-language `next-intl` routing (`fr`, `en`, `ar`, `ary` Moroccan Darija) with full RTL support, luxury editorial scroll-driven landing experience, Owner Intelligence Center preview shell with RTL-aware Recharts visualization, interactive Design System Gallery, and Vitest unit tests.
- **CI Pipeline (`.github/workflows/ci.yml`):** Automated lint, strict typecheck, SAST (`bandit`), unit/integration tests against PostgreSQL 18, Next.js production build, and Gitleaks secret scanning.

### Planned Milestones (Not Yet Implemented)
- **Phase 2:** Authentication, email verification, password reset, MFA enrollment, organizations, branches, RBAC, PostgreSQL RLS tables, onboarding wizard.
- **Phase 3:** Employee directory, invitations, role assignment, mandatory-justification employee removal with immediate session revocation & immutable audit trail.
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
