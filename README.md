# CAFFÉA

**Official Project Author:** Amine ADDAOU  
**Current Milestone:** Phases 0–12 Complete — Commercial Multi-Tenant Café Operating Platform, Financial Simulator, AI Platform, Optional Edge Vision & Verified Backup/Restore Drill  
**Platform Type:** Intelligent, modular, multi-tenant, multilingual (`FR`, `EN`, `AR`, `Darija` with native RTL) SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Core Principle:** Every café can run the complete core platform on day one without purchasing cameras, proprietary POS terminals, or specialized hardware. Computer vision and external integrations are strictly optional modules.

---

## Key Capabilities Implemented & Verified

- **Security-First Multi-Tenant Architecture (`PostgreSQL 18 + FORCE RLS`):**
  - 11 Alembic migrations creating **57 normalized PostgreSQL tables** (**53 with `FORCE ROW LEVEL SECURITY`**, **64 RLS policies**) and append-only immutability triggers (`audit_logs`, `employee_removal_records`, `stock_movements`, `business_reports`, `ai_tool_executions`, `loyalty_transactions`, `vision_events`, `billing_events`).
  - Argon2id password hashing, single-use hashed email verification with anti-enumeration resend, HttpOnly revocable sessions + double-submit `X-CSRF-Token`, encrypted TOTP MFA (`CAFFÉA` issuer) + 8 recovery codes, anti-bot honeypot, rate limiting, and step-up re-authentication.
  - Strict server-side route protection (`frontend/src/proxy.ts`) blocking all unauthenticated access to private owner workspaces.
- **Employee Lifecycle & Mandatory-Justification Removal (`/employees`, `/invitations/accept`):**
  - Directory with or without login accounts, magic-byte verified private photo uploads, single-use signed invitations, 9 roles / 37 granular permissions, and the full **Remove Employee** flow (mandatory written justification, last-owner `FOR UPDATE` lock, immediate org-scoped session revocation, global multi-org user preservation, confidential audit trail).
- **Daily Café Operations, Inventory, Suppliers & Maintenance (`/operations`, `/menu/[slug]`, `/inventory`, `/supplier-portal`, `/workforce`, `/equipment`):**
  - Product catalogue + CSV import, mobile-first public Digital Menu & deterministic server-priced QR ordering, interactive floor plan, reservations & waitlist, branch inventory + waste tracking + inter-branch transfers, strictly isolated **Restricted Supplier Portal**, Owner-approved purchase orders, factual workforce scheduling, and preventive equipment maintenance.
- **Business Intelligence, Financial Simulator, AI Agent Team & Automations (`/dashboard`, `/profile`, `/analytics`, `/assistant`, `/automations`, `/customers`):**
  - Interactive **Financial & Operational CFO Simulator** (4 café profiles, `MAD`/`EUR`/`USD`, Before/After P&L, Prime Cost %, break-even day, 12-month Recharts curve, 30-day roadmap, PDF export).
  - Deterministic SQL Business Intelligence, provider-independent **AI Gateway** (defaulting to zero-cost grounded `deterministic_local` with pluggable external LLM adapters) + 9 RBAC-bound specialized agents, idempotent dry-run Automation Engine, Loyalty Points Ledger, multilingual feedback triage, and consent-only marketing.
- **Optional Edge-First Smart Vision & Commercial Subscriptions (`/vision`, `/billing`):**
  - Optional camera analytics with permanent DB `CHECK (facial_recognition_disabled = TRUE)`, Morocco Law 09-08 / CNDP activation gate, human-only Smart Till Check reviews, and Apache-2.0/MIT `edge/` blueprint.
  - 6 configurable subscription tiers, backend quota enforcement (`402`), HMAC-SHA256 verified idempotent webhooks rejecting raw PAN/CVV (`422`), permanent `data_preservation_locked = TRUE`, and verified PostgreSQL 18 backup & isolated restore drill (`scripts/verify_backup_restore.sh`).

---

## Local Development Quickstart

### Prerequisites
- Node.js `22+` / `26 LTS` + `pnpm`
- Python `3.12+` + `uv` (or Docker Desktop for full Linux parity)
- Docker Desktop (for PostgreSQL 18 and Valkey 8)

### 1. Environment Variables
```bash
cp .env.example .env
# Replace every CHANGE_ME_* value with strong local secrets. Never commit .env.
```

### 2. Start PostgreSQL 18, Valkey 8 & Backend API (`http://localhost:8000`)
```bash
docker compose --profile dev up -d postgres valkey backend-dev
```

### 3. Run Frontend (`http://localhost:3000`)
```bash
cd frontend
pnpm install
pnpm dev
```

Visit:
- Landing & Financial Simulator: `http://localhost:3000/fr` (also `/en`, `/ar`, `/ary`)
- Registration & Sign In: `http://localhost:3000/fr/register` · `http://localhost:3000/fr/login`
- Authenticated Owner Dashboard & Profile Hub: `http://localhost:3000/fr/dashboard` · `http://localhost:3000/fr/profile`
- Backend Liveness: `http://localhost:8000/api/v1/health/live`

---

## Vercel Deployment (Single-Origin Multi-Service)

Root [`vercel.json`](./vercel.json) configures **Vercel Services** to deploy `frontend/` (Next.js 16) and `backend/` (FastAPI Python runtime) under one unified HTTPS origin (`/api/v1/*` → FastAPI, `/*` → Next.js) so first-party `HttpOnly; SameSite=Lax` session cookies work cleanly across all browsers.

Required production environment variables (never committed):
- `NEXT_PUBLIC_API_BASE_URL=/api/v1`
- `APP_ENV=preview` (or `production` once transactional email & custom domain are configured)
- `DATABASE_URL` & `DATABASE_MIGRATION_URL` (PostgreSQL 18 / Neon TLS URL)
- `SECRET_KEY` (64+ char random secret)
- `SESSION_COOKIE_SECURE=true`
- `ALLOWED_HOSTS` & `BACKEND_CORS_ORIGINS`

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
