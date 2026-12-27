# CAFFÉA

**Official Project Author:** Amine ADDAOU  
**Live Production URL:** https://caffea-ma.vercel.app  
**Public Repository:** https://github.com/amine-addaou/caffea  
**Platform Type:** Intelligent, modular, multi-tenant, multilingual (`FR`, `EN`, `AR`, `Darija` with native RTL) SaaS operating platform for cafés, coffee shops, and multi-branch hospitality businesses.

> **Fundamental Principle:** Every café can run the entire core platform on day one **without purchasing cameras, proprietary POS hardware, or specialized AI equipment**. Advanced modules (external LLMs, WhatsApp Business, POS connectors, and Edge Smart Vision) are strictly opt-in and automatically tailored during onboarding.

---

## Live Production Status (Vercel Services + Neon PostgreSQL 18)

CAFFÉA is deployed as a **single-origin multi-service application** on **Vercel Services** (Paris `cdg1`) backed by **Neon PostgreSQL 18** (`eu-central-1`):

- **Unified HTTPS Origin:** `https://caffea-ma.vercel.app` (`/api/v1/*` → FastAPI Python backend; `/*` → Next.js 16 frontend) so first-party `HttpOnly; Secure; SameSite=Lax` session cookies and CSRF tokens work cleanly across browsers.
- **Database & Tenant Isolation (`200 OK` on `/api/v1/health/ready`):** 12 Alembic migrations (`20261225_0001` → `20261226_0012`), **57 normalized application tables**, **53 tables with `FORCE ROW LEVEL SECURITY`**, **64 RLS policies**, **37 RBAC permissions**, and a dedicated least-privilege runtime role **`app_runtime`** (`NOSUPERUSER`, `NOBYPASSRLS`) enforcing tenant boundaries and append-only audit immutability at the PostgreSQL engine level.
- **24/7 Autonomous Scheduler:** Native **Vercel Schedule** (`*/15 * * * *`, timezone `Africa/Casablanca`) targeting `POST /api/v1/internal/scheduler/tick` authenticated via constant-time `CRON_SECRET` verification (verified `401` unauthenticated / `200 OK` authenticated), isolating every café inside its own `FORCE RLS` transaction.

---

## System Architecture

```mermaid
flowchart LR
    U["Browser / Mobile\n(FR, EN, AR, Darija + RTL)"] --> V["Vercel Edge\n(caffea-ma.vercel.app · cdg1)"]
    V -->|"/*"| FE["Next.js 16 + React + TypeScript\n(84 routes · Edge CDN assets)"]
    V -->|"/api/v1/*"| BE["FastAPI + SQLAlchemy Async\n(Modular Monolith)"]
    SCHED["Vercel Schedule 24/7\n(*/15 min · CRON_SECRET)"] --> BE
    BE -->|"TLS · app_runtime (NOBYPASSRLS)"| DB["Neon PostgreSQL 18\n(57 tables · 53 FORCE RLS)"]
    BE -->|"Provider-Independent Gateway"| AI["Gemini 2.5 / OpenAI-Compatible\n+ $0 Deterministic Local Fallback"]
    BE -->|"Optional Credentials"| MAIL["Email Service\n(SMTP / Resend)"]
    EDGE["Optional Café Edge Node\n(OpenCV + RTSP + SQLite Outbox)"] -->|"Anonymized JSON + X-Vision-Edge-Token"| BE
```

---

## Implemented & Verified Capabilities (Phases 0–12 + 24/7 Cloud)

- **Security-First Identity & Multi-Tenant RBAC (`/register`, `/login`, `/profile`, `/onboarding`):**
  - Separate global `users`, `organizations`, `branches`, `organization_memberships`, `roles`, `permissions`, and `employee_profiles`.
  - Argon2id password hashing, single-use hashed email verification with anti-enumeration resend, HttpOnly revocable sessions + double-submit `X-CSRF-Token`, encrypted TOTP MFA (`CAFFÉA` issuer) + 8 recovery codes, anti-bot honeypot, rate limiting, and step-up re-authentication.
  - Server-side route protection ([`frontend/src/proxy.ts`](./frontend/src/proxy.ts)) redirecting all unauthenticated requests on private workspaces to `/login`.
  - **Architecture-Aware Onboarding:** Each café declares available equipment (every question defaults to *"I don't have this equipment"*) and desired modules; CAFFÉA automatically provisions tailored 24/7 automation workflows matching that café's exact setup (no-camera, QR-only, POS, or camera-enabled).
- **Employee Management & Mandatory-Justification Removal (`/employees`, `/invitations/accept`):**
  - Employee profiles with or without login accounts, single-use signed invitations, 9 roles / 37 granular permissions, suspension, termination, and **Remove Employee** requiring a mandatory non-blank written justification, last-owner `FOR UPDATE` protection, immediate org-scoped session revocation, global multi-org user preservation, and immutable audit trail (`employee_removal_records`).
- **Café Operations, Digital Menu, QR Ordering & Floor Plan (`/operations`, `/menu/[slug]`):**
  - Product catalogue with categories, variants, allergens, branch availability, and CSV import; mobile-first public multilingual Digital Menu; server-priced QR ordering; interactive table floor plan; reservations & walk-in waitlist.
- **Inventory, Suppliers, Restricted Supplier Portal & Procurement (`/inventory`, `/supplier-portal`):**
  - Ingredients & stock quantities, append-only stock movements ledger, waste & unusual drop alerts, inter-branch transfers, manual or portal-based suppliers (strictly isolated via PostgreSQL RLS `app.current_supplier_id`), and owner-approved purchase orders, deliveries, and invoices.
- **Workforce, Equipment Maintenance & Business Intelligence (`/workforce`, `/equipment`, `/dashboard`, `/analytics`):**
  - Shift planning, attendance, operational tasks, shift handovers, equipment asset registry with preventive maintenance alerts, CFO Financial & Operational Simulator (`MAD`/`EUR`/`USD`), and deterministic SQL Business Intelligence reports distinguishing actual vs. estimated figures.
- **AI Platform & 24/7 Controlled Automations (`/assistant`, `/automations`, `/customers`):**
  - Provider-independent **AI Gateway** ([`backend/app/ai/gateway.py`](./backend/app/ai/gateway.py)) supporting native **Google Gemini** (`gemini-2.5-flash` + optional complex model for finance/forecasting), `openai_compatible` endpoints, PII scrubbing (`scrub_pii`), `<untrusted_data>` isolation, and automatic zero-cost `deterministic_local` fallback for 24/7 availability.
  - 10 RBAC-bound specialized agents (`owner_assistant`, `sales_analyst`, `inventory_agent`, `procurement_agent`, `workforce_agent`, `operations_agent`, `finance_agent`, `forecasting_agent`, `customer_experience_agent`, `marketing_agent`) with mandatory human approval gates on sensitive actions.
  - Idempotent Automation Engine with real-time event hooks (`low_inventory`, `new_order`, `unusual_activity`), 15-minute 24/7 scheduled ticks (daily briefings, overdue maintenance, stale camera watchdog), transactional email service ([`backend/app/services/email_service.py`](./backend/app/services/email_service.py)) supporting SMTP & Resend, loyalty ledger, feedback triage, and consent-only marketing drafts.
- **Optional Edge-First Smart Vision & Commercial Billing (`/vision`, `/billing`):**
  - Opt-in camera analytics with DB `CHECK (facial_recognition_disabled = TRUE)`, Morocco Law 09-08 / CNDP acknowledgment gate, human-review-only Smart Till Check alerts, and resilient `edge/` package featuring `RTSPReconnectPolicy` exponential backoff, `SQLiteOfflineEventBuffer` for offline resilience, privacy payload guards, and 60 s heartbeat payloads.
  - 6 configurable subscription tiers (final `MAD` prices intentionally pending market validation), backend quota enforcement (`402`), HMAC-SHA256 webhooks rejecting raw PAN/CVV (`422`), permanent `data_preservation_locked = TRUE`, and verified PostgreSQL 18 backup/restore drill ([`scripts/verify_backup_restore.sh`](./scripts/verify_backup_restore.sh)).

---

## Repository Structure

```text
caffea/
├── frontend/          # Next.js 16 (App Router, TypeScript, Tailwind, next-intl, Vitest)
├── backend/           # FastAPI, SQLAlchemy 2 Async, Pydantic v2, Alembic (12 migrations)
├── edge/              # Optional local café Smart Vision node (RTSP backoff, SQLite buffer, privacy guards)
├── infrastructure/    # Dockerfiles, PostgreSQL least-privilege bootstrap scripts
├── docs/              # Full living architecture, security, threat model, DB, AI, vision & ops docs
├── scripts/           # Backup & isolated restore verification scripts
├── docker-compose.yml # Local PostgreSQL 18, Valkey 8, and FastAPI dev stack
├── vercel.json        # Vercel Services (frontend + backend) & 15-minute 24/7 schedule
└── .env.example       # Safe placeholder environment template (zero real secrets)
```

---

## Local Development Quickstart

### Prerequisites
- Node.js `22+` + `pnpm`
- Docker Desktop (recommended for PostgreSQL 18, Valkey 8, and Linux Python parity)

### 1. Configure Environment Variables
```bash
cp .env.example .env
# Replace every CHANGE_ME_* value with strong local secrets. Never commit .env.
```

### 2. Start PostgreSQL 18, Valkey 8 & FastAPI Backend (`http://localhost:8000`)
```bash
docker compose --profile dev up -d postgres valkey backend-dev
docker compose --profile dev exec backend-dev alembic upgrade head
```

### 3. Start Next.js Frontend (`http://localhost:3000`)
```bash
cd frontend
pnpm install
pnpm dev
```

Local URLs:
- Public site & Financial Simulator: `http://localhost:3000/fr` (`/en`, `/ar`, `/ary`)
- Registration & Login: `http://localhost:3000/fr/register` · `http://localhost:3000/fr/login`
- Private Owner Workspace & Profile Hub: `http://localhost:3000/fr/dashboard` · `http://localhost:3000/fr/profile`
- API Liveness & Readiness: `http://localhost:8000/api/v1/health/live` · `http://localhost:8000/api/v1/health/ready`

---

## Running Quality & Security Checks

```bash
# Backend lint, strict typing, SAST, and unit tests (inside Linux container)
docker compose --profile dev exec -T backend-dev sh -c "ruff check app tests && mypy app && bandit -c pyproject.toml -r app -q && pytest -q"

# Edge 24/7 Smart Vision pipeline & privacy guard tests
docker run --rm -v "$PWD:/repo:ro" -w /repo -e PYTHONPATH=/repo ai-cafe-intelligence-backend-dev pytest edge/tests/test_edge_pipeline.py -q

# Frontend tests, TypeScript check, ESLint, and production build
cd frontend && pnpm vitest run && pnpm exec tsc --noEmit && pnpm lint && pnpm build
```

---

## Cloud Environment Variables (Vercel — Never Commit Secrets)

Configure in **Vercel → Project Settings → Environment Variables** (`Production` and `Preview`):

| Category | Variables | Notes |
| --- | --- | --- |
| **Core Runtime** | `NEXT_PUBLIC_API_BASE_URL=/api/v1`, `APP_ENV`, `SECRET_KEY`, `SESSION_COOKIE_SECURE=true`, `ALLOWED_HOSTS`, `BACKEND_CORS_ORIGINS` | Active on `caffea-ma.vercel.app` |
| **Database (RLS)** | `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `APP_RUNTIME_DATABASE_URL` | Runtime uses `app_runtime` (`NOBYPASSRLS`) |
| **24/7 Scheduler** | `CRON_SECRET` | Authenticates `POST /api/v1/internal/scheduler/tick` |
| **Transactional Email (Optional)** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM` *(or `RESEND_API_KEY`)* | Supports Gmail App Password, Brevo, or Resend |
| **External LLM (Optional)** | `GEMINI_API_KEY` *(optional `AI_GATEWAY_COMPLEX_MODEL=gemini-2.5-pro`)* | Automatically falls back to `$0` local grounded mode |
| **Scale & Storage (Optional)** | `VALKEY_URL` (Upstash Redis), `S3_*` (Cloudflare R2), `SENTRY_DSN` | Unconfigured by default until provisioned |

---

## Honest Status & Next Milestones Before Public Commercial Launch

See [`docs/KNOWN_LIMITATIONS.md`](./docs/KNOWN_LIMITATIONS.md) for transparent boundaries. Remaining work before commercial pilot opening:

1. **Cloud Credentials Provisioning:** Add SMTP/Resend email credentials, `GEMINI_API_KEY`, Upstash Redis (`VALKEY_URL`), Cloudflare R2 private storage (`S3_*`), and Sentry/Uptime monitoring on Vercel.
2. **Advanced AI & 24/7 Automations:** SSE response streaming, RBAC multi-tool function calling, 50-scenario multilingual evaluation suite (`FR`/`EN`/`AR`/`Darija`), multimodal supplier invoice OCR, remaining event hooks (`new_reservation`, `create_staff_order`, `employee_action`), per-timezone Cron digests & DLQ retries, and official Meta WhatsApp Business Cloud API integration.
3. **Optional Smart Vision Field Validation:** Runnable multi-camera `edge/runner.py` + `edge/Dockerfile`, Apache-2.0/MIT model evaluation (RT-DETR / RF-DETR / YOLOX + MIT ByteTrack) annotated in CVAT on authorized café footage, and formal Morocco Law 09-08 / CNDP review prior to live camera deployment.
4. **Commercialization & Pilot Café:** Market-validated `MAD` pricing, official Moroccan/international payment credentials (CMI / Payzone / Stripe), final custom domain (`caffea.ma` under `APP_ENV=production`), Neon backup restore verification, and a 2–4 week pilot café rollout.

---

## Documentation Index

All technical documents are maintained in [`docs/`](./docs/):

- [PROJECT_SPECIFICATION.md](./docs/PROJECT_SPECIFICATION.md) · [ARCHITECTURE.md](./docs/ARCHITECTURE.md) · [DATABASE_DESIGN.md](./docs/DATABASE_DESIGN.md)
- [SECURITY.md](./docs/SECURITY.md) · [THREAT_MODEL.md](./docs/THREAT_MODEL.md) · [PRIVACY_AND_DATA_RETENTION.md](./docs/PRIVACY_AND_DATA_RETENTION.md)
- [API_DOCUMENTATION.md](./docs/API_DOCUMENTATION.md) · [AI_MODELS.md](./docs/AI_MODELS.md) · [AI_AGENT_DESIGN.md](./docs/AI_AGENT_DESIGN.md) · [COMPUTER_VISION.md](./docs/COMPUTER_VISION.md)
- [DEPLOYMENT.md](./docs/DEPLOYMENT.md) · [BACKUP_AND_RECOVERY.md](./docs/BACKUP_AND_RECOVERY.md) · [TESTING_STRATEGY.md](./docs/TESTING_STRATEGY.md)
- [DEVELOPMENT_ROADMAP.md](./docs/DEVELOPMENT_ROADMAP.md) · [PROGRESS.md](./docs/PROGRESS.md) · [DECISIONS.md](./docs/DECISIONS.md) · [KNOWN_LIMITATIONS.md](./docs/KNOWN_LIMITATIONS.md) · [COST_ESTIMATION.md](./docs/COST_ESTIMATION.md)
- [YOUSSEF_ALAOUI_HICHAMI_TASKS.md](./docs/YOUSSEF_ALAOUI_HICHAMI_TASKS.md) — Pilotage Cloud, Sécurité & Commercialisation (tâches complètes, P0/P2)
- [EMAIL_DELIVERABILITY.md](./docs/EMAIL_DELIVERABILITY.md) — SPF/DKIM/DMARC, volume limits, inbox-not-spam playbook
- [TEAM_SECRETS_VAULT.md](./docs/TEAM_SECRETS_VAULT.md) — Free 5-member Infisical EU secrets vault & non-destructive Vercel Sync guide
- [CNDP_COMPLIANCE_KIT.md](./docs/CNDP_COMPLIANCE_KIT.md) — Morocco Law 09-08 / CNDP signage & optional Edge camera deployment guide
