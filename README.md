# AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phases 0–12 Complete — Commercial SaaS Core, AI Platform, Optional Edge Vision, Subscriptions/Entitlements & Verified Backup/Restore Drill  
**Platform Type:** Intelligent, modular, multi-tenant SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can use the full core operating platform without purchasing cameras, AI edge hardware, or specialized equipment. Computer vision and external integrations are strictly optional modules.

---

## Current Implementation Status (Phases 0–12 Complete)

### Implemented & Verified on Live PostgreSQL 18
- **Monorepo & Container Infrastructure:** Git repository, `.env.example` (placeholders only), `docker-compose.yml` (PostgreSQL 18, Valkey 8, optional MinIO storage, `dev` Linux backend runner, and non-root `read_only` `app` profiles), PostgreSQL least-privilege role bootstrap (`db_migrator` + `app_runtime` with `NOSUPERUSER`, `NOBYPASSRLS`), and verified live backup & isolated restoration drill (`scripts/verify_backup_restore.sh`).
- **Complete Multi-Tenant Backend & Optional Edge Package (`backend/`, `edge/`):**
  - Alembic migrations `20261225_0001` through `20261225_0011` creating **57 normalized PostgreSQL 18 tables** (**53 tables with `FORCE ROW LEVEL SECURITY`**, **64 RLS policies**) and append-only immutable triggers on `audit_logs`, `employee_removal_records`, `stock_movements`, `business_reports`, `ai_tool_executions`, `loyalty_transactions`, `vision_events`, and `billing_events`.
  - **Identity & Multi-Tenancy (Phases 2–3):** Argon2id auth, email verification, TOTP MFA + recovery codes, step-up re-authentication, CSRF, multi-org switching, 9 system roles, 37 granular permissions, zero-camera equipment onboarding, Employee Management, and **Mandatory-Justification Employee Removal** with session revocation & immutable audit history.
  - **Café Operations, Inventory, Workforce & BI (Phases 4–7):** Product catalogue + CSV import, public digital menu & server-priced QR ordering, floor plan, reservations & waitlist, inventory + inter-branch transfers, **Restricted Supplier Portal** (zero internal café access), Owner-approved Purchase Orders, private invoice/maintenance storage, factual workforce scheduling, preventive equipment maintenance, and deterministic SQL Business Intelligence.
  - **AI Platform, Automations, CX & Optional Smart Vision (Phases 8–11):** Provider-independent AI Gateway (defaulting to zero-cost grounded `deterministic_local`), AI Owner Assistant + 9 specialized RBAC-bound agents, idempotent dry-run Automation Engine & Owner Notifications, Loyalty Points Ledger + public feedback triage + consent-only marketing, and **Optional Edge-First Smart Vision** (`Apache-2.0` stack, permanent zero-facial-recognition DB constraint, Morocco Law 09-08 / CNDP gate, human-only Smart Till Check reviews).
  - **Commercial Subscriptions & Billing Architecture (Phase 12):** 6 configurable commercial plan tiers (`trial`, `basic`, `professional`, `advanced_ai`, `multi_branch`, `enterprise` — final prices pending market validation), real backend quota enforcement (`max_branches`, `max_employees`, `max_camera_channels`, `smart_vision_enabled`), immutable `billing_events` ledger, HMAC-SHA256 verified idempotent webhooks (strictly rejecting raw card numbers), and permanent `data_preservation_locked = TRUE` guaranteeing expired subscriptions never silently delete café data.
- **Multilingual Frontend & Luxury Editorial Design System (`frontend/`):**
  - Next.js 16.5 + React 19 + TypeScript strict + Tailwind CSS 4.3 + `next-intl` (`fr`, `en`, `ar`, `ary` Moroccan Darija with native RTL mirroring).
  - Editorial landing showcase, `/register`, `/login`, `/onboarding`, live KPI `/dashboard`, `/analytics`, `/assistant`, `/automations`, `/customers`, `/vision` (optional), `/billing`, `/employees`, `/invitations/accept`, `/operations`, `/menu/[slug]`, `/inventory`, `/supplier-portal`, `/workforce`, `/equipment`, and `/design-system`.
- **CI Pipeline (`.github/workflows/ci.yml`):** Automated Alembic migrations + live PostgreSQL 18 RLS & edge pytest, `mypy --strict`, `ruff`, `bandit`, frontend lint/typecheck/Vitest/Next.js standalone build, and Gitleaks secret scanning.

### Pre-Commercialization Owner Checklist (External Approvals & Services Required)
- Provision Staging & Production cloud hosting (Vercel / EU container host, Managed PostgreSQL 18 with PITR, Valkey, Private Cloudflare R2/S3, Sentry).
- Configure approved merchant credentials for payment gateways (CMI / Payzone Morocco / Stripe), transactional email (Resend / Brevo), and official WhatsApp Business Cloud API.
- Finalize commercial MAD/EUR subscription pricing after pilot café cost telemetry.
- Complete formal external Morocco Law 09-08 / CNDP legal review (and real café footage evaluation via CVAT) before activating optional Smart Vision in live venues.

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
