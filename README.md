# AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phase 4 — Café Operations (Catalogue, CSV Import, Public Multilingual Digital Menu, QR Ordering, Floor Plan Tables & Reservations — Verified on Live PostgreSQL 18)  
**Platform Type:** Intelligent, modular, multi-tenant SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can use the full core operating platform without purchasing cameras, AI edge hardware, or specialized equipment. Computer vision and external integrations are strictly optional modules.

---

## Current Implementation Status (Phases 1–4)

### Implemented in Phases 1–4
- **Monorepo & Container Infrastructure:** Git repository, `.env.example` (placeholders only), `docker-compose.yml` (PostgreSQL 18, Valkey 8, optional MinIO storage, `dev` Linux backend runner, and non-root `read_only` `app` profiles), and PostgreSQL least-privilege role bootstrap (`db_migrator` + `app_runtime` with `NOSUPERUSER`, `NOBYPASSRLS`, RLS session helpers, and `prevent_audit_mutation()`).
- **Security, Identity, Multi-Tenancy, Employees & Café Operations (`backend/`):**
  - Alembic migrations `20261225_0001`, `20261225_0002`, and `20261225_0003` creating 22 normalized PostgreSQL 18 tables with `FORCE ROW LEVEL SECURITY` on every tenant table and append-only immutable triggers on `audit_logs` and `employee_removal_records`.
  - Full Auth, TOTP MFA + recovery codes, Revocable Sessions, CSRF, Organizations, Branches, 9 System Roles, 37 Granular Permissions, Zero-Camera Equipment Onboarding, and **Employee Management + Mandatory-Justification Removal** (private magic-byte validated photos, single-use signed invitations, step-up re-auth, non-blank justification validation, last-active-owner lock, immediate org-scoped session & invite revocation, multi-org global-user preservation, confidential removal history).
  - **Café Operations (Phase 4):** Product categories & full catalogue (ingredients, allergens, variants, options, promotions, branch-specific availability), UTF-8 CSV bulk import with row-by-row error reports, interactive table floor plan with 5 operational statuses, opaque signed QR codes for dine-in/takeaway/delivery, unauthenticated public digital menu & deterministic server-priced QR ordering (no client price tampering), opaque customer order tracking without PII exposure, live staff order queue, and reservations + walk-in waitlist.
- **Multilingual Frontend & Luxury Editorial Design System (`frontend/`):**
  - Next.js 16.5 + React 19 + TypeScript strict + Tailwind CSS 4.3 + `next-intl` (`fr`, `en`, `ar`, `ary` Moroccan Darija with native RTL mirroring).
  - Editorial 3-chapter landing showcase, `/register`, `/login`, 4-step `/onboarding`, live `/dashboard`, `/employees`, `/invitations/accept`, `/operations` (Catalogue & CSV Import, Live Orders Queue, Interactive Floor Plan & QR Codes, Reservations & Waitlist), customer-facing `/menu/[slug]` (multilingual mobile-first digital menu, QR cart, live order tracker, table reservation form), and `/design-system`.
- **CI Pipeline (`.github/workflows/ci.yml`):** Automated Alembic migrations + live PostgreSQL 18 RLS pytest, `mypy --strict`, `ruff`, `bandit`, frontend lint/typecheck/Vitest/Next.js standalone build, and Gitleaks secret scanning.

### Planned Milestones (Not Yet Implemented)
- **Phase 5 (Next):** Inventory management, stock movements, waste tracking, supplier directory, restricted Supplier Portal, purchase orders, deliveries, and invoices.
- **Phases 6–12:** Workforce scheduling & equipment maintenance, deterministic BI analytics, provider-independent AI Gateway & specialized agents, Automation Engine, customer intelligence, optional Smart Vision (Apache-2.0 stack + CNDP review), and commercial billing/production launch.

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
