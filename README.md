# AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phase 10 — Customer Intelligence, Loyalty Ledger, Feedback Triage & Consent Marketing (Verified on Live PostgreSQL 18)  
**Platform Type:** Intelligent, modular, multi-tenant SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can use the full core operating platform without purchasing cameras, AI edge hardware, or specialized equipment. Computer vision and external integrations are strictly optional modules.

---

## Current Implementation Status (Phases 1–10)

### Implemented in Phases 1–10
- **Monorepo & Container Infrastructure:** Git repository, `.env.example` (placeholders only), `docker-compose.yml` (PostgreSQL 18, Valkey 8, optional MinIO storage, `dev` Linux backend runner, and non-root `read_only` `app` profiles), and PostgreSQL least-privilege role bootstrap (`db_migrator` + `app_runtime` with `NOSUPERUSER`, `NOBYPASSRLS`, RLS session helpers, and `prevent_audit_mutation()`).
- **Security, Identity, Multi-Tenancy, Operations, Inventory, Workforce, Equipment, BI, AI, Automations & Customer Intelligence (`backend/`):**
  - Alembic migrations `20261225_0001` through `20261225_0009` creating **51 normalized PostgreSQL 18 tables** with `FORCE ROW LEVEL SECURITY` on every tenant/supplier table and append-only immutable guarantees on `audit_logs`, `employee_removal_records`, `stock_movements`, `business_reports`, `ai_tool_executions`, and `loyalty_transactions`.
  - Full Auth, TOTP MFA + recovery codes, Revocable Sessions, CSRF, Organizations, Branches, 9 System Roles, 37 Granular Permissions, Zero-Camera Equipment Onboarding, **Employee Management + Mandatory-Justification Removal**, **Café Operations**, **Inventory/Suppliers/Restricted Supplier Portal/Procurement**, **Workforce & Preventive Equipment Maintenance**, **Deterministic Business Intelligence**, **Provider-Independent AI Gateway + 9 Specialized Agents**, and **Controlled Idempotent Automation Engine & Multi-Channel Owner Notifications**.
  - **Customer Intelligence, Loyalty & Consent Marketing (Phase 10):** Privacy-minimized customer profiles, append-only **Loyalty Points Ledger** (`bronze` / `silver` / `gold` / `platinum` tiers with non-negative balance protection), unauthenticated public guest feedback submission (`POST /public/feedback/{org_slug}` via scoped RLS) with deterministic multilingual sentiment/category triage (`fr`/`en`/`ar`/`ary`), resolution workflow, multilingual marketing copy drafts (grounded in real menu items), explicit **opt-in consent filtering**, and Owner `org.settings.manage` approval-gated campaign dispatch with honest unconfigured external channel status.
- **Multilingual Frontend & Luxury Editorial Design System (`frontend/`):**
  - Next.js 16.5 + React 19 + TypeScript strict + Tailwind CSS 4.3 + `next-intl` (`fr`, `en`, `ar`, `ary` Moroccan Darija with native RTL mirroring).
  - Editorial landing showcase, `/register`, `/login`, `/onboarding`, live KPI `/dashboard`, `/analytics`, `/assistant`, `/automations`, `/customers`, `/employees`, `/invitations/accept`, `/operations`, `/menu/[slug]`, `/inventory`, `/supplier-portal`, `/workforce`, `/equipment`, and `/design-system`.
- **CI Pipeline (`.github/workflows/ci.yml`):** Automated Alembic migrations + live PostgreSQL 18 RLS pytest, `mypy --strict`, `ruff`, `bandit`, frontend lint/typecheck/Vitest/Next.js standalone build, and Gitleaks secret scanning.

### Planned Milestones (Not Yet Implemented)
- **Phase 11 (Next):** Optional Edge-First Smart Vision — camera registry, zone setup, edge event ingestion API, Apache-2.0 (`RF-DETR`/`RT-DETR`) + MIT (`ByteTrack`) edge blueprint, People Counting, Occupancy Intelligence, Counter Eye, Smart Till Check (human-review alerts only), strictly zero facial recognition, and Morocco Law 09-08 / CNDP legal review gate.
- **Phase 12:** Commercialization — subscriptions, backend-enforced entitlements, grace-period preservation, approved payment provider architecture (CMI / Payzone / Stripe), load/security verification, backup restoration drills, and production launch prep.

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
