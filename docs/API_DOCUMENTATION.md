# API Documentation — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Base Prefix:** `/api/v1`  
**OpenAPI Interactive Docs (Development / Preview Only):** `/api/docs`

## Global Contract
- **Correlation Header:** Every response returns `X-Request-ID` (propagated if provided as safe ASCII ≤ 64 chars, otherwise generated UUIDv4).
- **Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`.
- **Error Format:** RFC 7807 `application/problem+json` containing `type`, `code`, `title`, `status`, `detail`, `instance`, and `request_id`. Internal stack traces are never returned.

## Implemented Endpoints (Phase 1)

### `GET /api/v1/health/live`
Fast process liveness probe (no external I/O).
- **200 OK:** `{ "status": "ok", "service": "AI CAFE INTELLIGENCE", "version": "0.1.0", "timestamp": "..." }`

### `GET /api/v1/health/ready`
Verifies PostgreSQL connectivity and asserts the active database role has `rolsuper = false` and `rolbypassrls = false`.
- **200 OK:** `{ "status": "ready", "checks": { "database": { "status": "ok", "detail": "connected (role=app_runtime, rls_enforced=true)" } }, "timestamp": "..." }`
- **503 Service Unavailable:** Returned if PostgreSQL is unreachable or connected with an unsafe superuser/bypassrls role.

### `GET /api/v1/meta`
Returns non-sensitive platform capabilities, supported locales (`fr`, `en`, `ar`, `ary` with `ltr`/`rtl` direction), default currency (`MAD`), default timezone (`Africa/Casablanca`), `camera_required: false`, and implemented vs planned milestones.

## Implemented Endpoints (Phase 2 — Authentication, Organizations, Branches, RBAC & Audit)

### Authentication & Identity (`/api/v1/auth/*`)
- `POST /api/v1/auth/register` — Register global owner account (Argon2id + single-use email verification token).
- `POST /api/v1/auth/verify-email` — Consume single-use verification token.
- `POST /api/v1/auth/login` — Authenticate with lockout & rate limiting, supports TOTP MFA + single-use recovery codes, issues `HttpOnly` session cookie + `aci_csrf` cookie.
- `POST /api/v1/auth/logout` & `POST /api/v1/auth/logout-all` — Immediately revoke active or all user sessions.
- `POST /api/v1/auth/password-reset/request` & `POST /api/v1/auth/password-reset/confirm` — Zero-enumeration recovery that revokes all active sessions upon reset.
- `POST /api/v1/auth/step-up` — Re-verify password or TOTP for high-risk actions.
- `POST /api/v1/auth/mfa/setup`, `POST /api/v1/auth/mfa/confirm`, `POST /api/v1/auth/mfa/disable` (step-up gated).
- `GET /api/v1/auth/me` — Return global profile, active org, active role, granular permissions, and all active memberships.
- `POST /api/v1/auth/switch-organization` — Switch active tenant session strictly among caller's active memberships.

### Organizations, Onboarding, Branches, Roles & Audit
- `POST /api/v1/organizations` — Create café tenant, primary branch, 9 system roles, and owner membership.
- `GET /api/v1/organizations/current` (`org.read`) & `PATCH /api/v1/organizations/current` (`org.settings.manage`).
- `PUT /api/v1/organizations/current/onboarding` (`org.settings.manage`) — Equipment questionnaire (all items allow `"none"`) + module auto-configuration.
- `GET /api/v1/branches` (`branches.read`), `POST /api/v1/branches` (`branches.manage`), `PATCH /api/v1/branches/{branch_id}` (`branches.manage`).
- `GET /api/v1/roles` (`roles.read`) & `GET /api/v1/audit-logs` (`audit_logs.read`).

## Implemented Endpoints (Phase 3 — Employees, Invitations, Private Photos & Mandatory Removal)
- `GET /api/v1/employees` (`employees.read`), `POST /api/v1/employees` (`employees.create`), `GET /api/v1/employees/{employee_id}` (`employees.read`), `PATCH /api/v1/employees/{employee_id}` (`employees.update`).
- `POST /api/v1/employees/{employee_id}/photo` (`employees.update`, magic-byte verified JPEG/PNG/WebP ≤ 2 MiB) & `GET /api/v1/employees/{employee_id}/photo` (`employees.read`, private tenant-isolated stream).
- `POST /api/v1/employees/{employee_id}/suspend` & `POST /api/v1/employees/{employee_id}/reactivate` (`employees.suspend`).
- `POST /api/v1/employees/{employee_id}/remove` (`employees.remove` + step-up re-authentication + mandatory structured reason & written justification ≥ 12 meaningful chars + confirmation; revokes membership, org sessions, and pending invites while preserving global user & historical records).
- `GET /api/v1/employees/removal-history` (`employees.removal_audit.read` — confidential append-only removal justification history).
- `GET /api/v1/invitations`, `POST /api/v1/invitations`, `DELETE /api/v1/invitations/{invitation_id}` (`employees.invite`) & `POST /api/v1/invitations/accept` (single-use signed token acceptance).

## Implemented Endpoints (Phase 4 — Café Operations, Public Digital Menu, QR Ordering, Floor Plan & Reservations)

### Catalogue & CSV Import
- `GET /api/v1/categories` (`products.read`), `POST /api/v1/categories` & `PATCH /api/v1/categories/{category_id}` (`products.manage`).
- `GET /api/v1/products` (`products.read`), `POST /api/v1/products` & `PATCH /api/v1/products/{product_id}` (`products.manage`).
- `POST /api/v1/products/import-csv` (`products.manage` — UTF-8 CSV bulk create/update with row-by-row validation error report).

### Interactive Tables, Signed QR Codes, Orders & Reservations (Authenticated Tenant Scope)
- `GET /api/v1/tables` (`tables.read`), `POST /api/v1/tables` & `PATCH /api/v1/tables/{table_id}` (`tables.manage`).
- `GET /api/v1/qr-codes` (`tables.read`), `POST /api/v1/qr-codes` & `PATCH /api/v1/qr-codes/{qr_id}` (`tables.manage`).
- `GET /api/v1/orders` (`orders.read`), `POST /api/v1/orders` (`orders.create`), `PATCH /api/v1/orders/{order_id}/status` (`orders.update`).
- `GET /api/v1/reservations` (`reservations.read`), `POST /api/v1/reservations` & `PATCH /api/v1/reservations/{reservation_id}` (`reservations.manage` — includes walk-in waitlist and table assignment).

### Public Customer Endpoints (Unauthenticated, Strictly Scoped via PostgreSQL RLS GUCs)
- `GET /api/v1/public/menu/{org_slug}?qr_code=...` — Active public digital menu and optional table/mode resolution; increments QR scan counter with zero private tenant exposure.
- `POST /api/v1/public/orders` — Submit QR order with deterministic server-side pricing from PostgreSQL products/variants/options + organization tax rate; returns opaque `tracking_token`.
- `GET /api/v1/public/orders/{tracking_token}` — Track live order status via SHA-256 hashed opaque token (zero PII or internal IDs exposed).
- `POST /api/v1/public/reservations/{org_slug}` — Submit customer table reservation returning a confirmation code (`RES-*`).

## Implemented Endpoints (Phase 5 — Inventory, Suppliers, Procurement & Restricted Supplier Portal)

### Café Inventory & Append-Only Stock Ledger
- `GET /api/v1/inventory/items` (`inventory.read`), `POST /api/v1/inventory/items` & `PATCH /api/v1/inventory/items/{item_id}` (`inventory.update`).
- `GET /api/v1/inventory/movements` (`inventory.read`), `POST /api/v1/inventory/movements` (`inventory.update` — waste, adjustments, consumption with unusual-change detection).
- `POST /api/v1/inventory/transfers` (`inventory.update` — atomic inter-branch stock transfer with paired `transfer_out`/`transfer_in` ledger entries).
- `GET /api/v1/inventory/alerts` (`inventory.read` — low stock, expiring/expired, and recent unusual stock change alerts).

### Café Suppliers, Portal Invitations, Procurement & Private Invoices
- `GET /api/v1/suppliers` (`inventory.read`), `POST /api/v1/suppliers` & `PATCH /api/v1/suppliers/{supplier_id}` (`suppliers.manage`).
- `GET/POST /api/v1/suppliers/{supplier_id}/portal-access|portal-invitations` & `POST .../revoke` (`suppliers.manage`).
- `GET/POST/PATCH /api/v1/suppliers/{supplier_id}/catalogue` & `GET/POST /api/v1/suppliers/{supplier_id}/messages`.
- `GET /api/v1/purchase-orders` (`inventory.read`), `POST /api/v1/purchase-orders` (`po.create`), `POST /api/v1/purchase-orders/{po_id}/decision` (`po.approve` — Owner financial approval gate), `POST .../confirm-manual` (`suppliers.manage`), `POST .../receive` (`inventory.update` — goods receipt auto-crediting stock).
- `GET /api/v1/deliveries`, `PUT /api/v1/purchase-orders/{po_id}/delivery`.
- `GET/POST /api/v1/supplier-invoices`, `PATCH /api/v1/supplier-invoices/{invoice_id}` (`po.approve`), `POST/GET /api/v1/supplier-invoices/{invoice_id}/file` (magic-byte verified private PDF/JPEG/PNG/WebP invoice storage).

### Restricted Supplier Portal (`/api/v1/supplier-portal/*` — Zero Internal Café Access)
- `POST /api/v1/supplier-portal/invitations/accept` & `GET /api/v1/supplier-portal/relationships`.
- `GET/PATCH /api/v1/supplier-portal/{supplier_id}/profile`, `GET/POST/PATCH .../catalogue`, `GET .../purchase-orders`, `POST .../purchase-orders/{po_id}/confirm`, `GET .../deliveries`, `PUT .../purchase-orders/{po_id}/delivery`, `GET/POST .../invoices`, `POST/GET .../invoices/{invoice_id}/file`, `GET/POST .../messages`.

## Implemented Endpoints (Phase 6 — Workforce Scheduling & Preventive Equipment Maintenance)

### Workforce (`/api/v1/workforce/*`)
- `GET /api/v1/workforce/shifts` (`org.read`), `POST /api/v1/workforce/shifts` & `PATCH /api/v1/workforce/shifts/{shift_id}` (`workforce.manage`).
- `GET /api/v1/workforce/attendance`, `POST /api/v1/workforce/attendance/clock-in`, `POST /api/v1/workforce/attendance/{attendance_id}/clock-out` (`workforce.manage` — factual logs with worked-minute calculation; zero automated employee scoring).
- `GET /api/v1/workforce/tasks` (`org.read`), `POST /api/v1/workforce/tasks` & `PATCH /api/v1/workforce/tasks/{task_id}` (`workforce.manage`).
- `GET /api/v1/workforce/handovers` (`org.read`), `POST /api/v1/workforce/handovers`, `POST /api/v1/workforce/handovers/{handover_id}/acknowledge` (`workforce.manage`).

### Equipment Maintenance (`/api/v1/equipment/*` — `equipment.manage`)
- `GET/POST /api/v1/equipment`, `PATCH /api/v1/equipment/{equipment_id}`.
- `GET /api/v1/equipment/reminders` — Overdue/due-soon preventive maintenance, expiring warranties, open incidents, and 90-day recurring-incident inspection recommendations.
- `GET/POST /api/v1/equipment/{equipment_id}/maintenance`, `PATCH /api/v1/equipment/maintenance/{record_id}` (completing preventive maintenance auto-advances `next_maintenance_due`).
- `POST/GET /api/v1/equipment/maintenance/{record_id}/attachment` — Magic-byte verified private PDF/JPEG/PNG/WebP technician reports & invoices.

## Implemented Endpoints (Phase 7 — Deterministic Business Intelligence & Historical Reports)
- `GET /api/v1/analytics/overview` (`reports.operational.read`, `?period=today|7d|30d|custom&start_date=...&end_date=...&branch_id=...`) — Live operational KPIs, daily sales series, top & underperforming products, inventory/waste valuation, and operational alert counts with explicit provenance.
- `GET /api/v1/analytics/financial` (`reports.financial.read`) — Strictly financial-role-gated gross/net sales, tax, procurement spend, supplier invoices, waste & maintenance costs, and estimated operating margin (`null` when revenue is 0, with documented assumptions).
- `GET /api/v1/analytics/branches` (`reports.operational.read`) — Multi-branch performance comparison bounded to caller's permitted branches.
- `GET /api/v1/reports`, `POST /api/v1/reports`, `GET /api/v1/reports/{report_id}`, `GET /api/v1/reports/{report_id}/export.csv` (`reports.operational.read`, plus `reports.financial.read` enforced on `financial_summary` snapshots; CSV export neutralizes spreadsheet formula injection and records an audit event).

## Implemented Endpoints (Phase 8 — Provider-Independent AI Gateway & Specialized Agent Team)
- `GET /api/v1/ai/agents` (`ai.assistant.use`) — Lists all specialized agents, required permissions, capabilities, and `autonomous_mutations_allowed: false`.
- `POST /api/v1/ai/assistant/ask` (`ai.assistant.use`) — Routes multilingual (`fr`, `en`, `ar`, `ary`) queries through prompt-injection screening, RBAC-checked deterministic backend tools, provider-independent AI Gateway with fallback, append-only tool audit logging, and approval-gated action proposals.
- `GET /api/v1/ai/conversations` & `GET /api/v1/ai/conversations/{conversation_id}` (`ai.assistant.use` — strictly user- and tenant-scoped).
- `GET /api/v1/ai/usage` (`ai.assistant.use`) — Monthly organization quota, token & cost metering, active/fallback provider status, and recent append-only tool execution audit trail.

## Implemented Endpoints (Phase 9 — Controlled Idempotent Automations & Owner Notifications)
- `GET/POST /api/v1/automations/workflows`, `PATCH /api/v1/automations/workflows/{workflow_id}` (`automation.manage` — active/paused/disabled lifecycle).
- `POST /api/v1/automations/workflows/{workflow_id}/trigger` (`automation.manage` — supports `dry_run` test mode, condition matching, unique `idempotency_key` deduplication, and approval gates).
- `GET /api/v1/automations/executions` & `POST /api/v1/automations/executions/{execution_id}/decision` (`automation.manage` — approve/reject gated executions).
- `GET/PUT /api/v1/notifications/preferences` (`org.read`), `GET /api/v1/notifications` (`org.read`), `POST /api/v1/notifications/{notification_id}/read` (`org.read`), and `POST /api/v1/notifications/dispatch` (`automation.manage` — strictly enforces authorized recipients on confidential alerts).

## Implemented Endpoints (Phase 10 — Customer Intelligence, Loyalty, Feedback & Consent Marketing)
- `GET /api/v1/customers` (`orders.read`), `POST /api/v1/customers` & `PATCH /api/v1/customers/{customer_id}` (`orders.create` — privacy-minimized profiles & explicit marketing opt-in consent).
- `POST /api/v1/customers/{customer_id}/loyalty` (`orders.create` — append-only earn/redeem/adjust ledger with non-negative balance protection & automatic loyalty tier calculation) & `GET /api/v1/customers/{customer_id}/loyalty` (`orders.read`).
- `POST /api/v1/public/feedback/{org_slug}` (unauthenticated, scoped via `app_public_org_slug()` RLS — guest ratings & multilingual sentiment/category classification without exposing internal tenant data).
- `GET /api/v1/feedback`, `GET /api/v1/feedback/summary`, `PATCH /api/v1/feedback/{feedback_id}` (`reports.operational.read` — review intelligence & resolution workflow).
- `POST /api/v1/marketing/campaigns/draft-copy` (`products.manage` — multilingual `fr`/`en`/`ar`/`ary` campaign copy grounded in active menu items).
- `GET /api/v1/marketing/campaigns` (`reports.operational.read`), `POST /api/v1/marketing/campaigns` (`products.manage` — creates draft awaiting Owner approval, strictly targeting opted-in customers), `POST /api/v1/marketing/campaigns/{campaign_id}/decision` (`org.settings.manage` — Owner approve/reject gate; external channels honestly record `queued_external_unconfigured` until credentials are configured).

## Implemented Endpoints (Phase 11 — Optional Edge-First Smart Vision & CNDP Gate)
- `GET /api/v1/vision/overview` (`vision.manage`) — Zero-camera independence status (`camera_required: false`), camera counts, 24h People Counting, latest zone occupancy, Counter Eye average wait, pending human review count, and explicit CNDP/real-footage validation notices.
- `GET/POST /api/v1/vision/cameras`, `PATCH /api/v1/vision/cameras/{camera_id}` (`vision.manage` — Fernet-encrypted/masked RTSP, hard `0–90d` retention cap, permanent `facial_recognition_disabled: true`, activation blocked until CNDP & public signage confirmed).
- `POST /api/v1/vision/cameras/{camera_id}/cndp-acknowledge` (`vision.manage` — records Morocco Law 09-08 / CNDP review & visible public signage attestation).
- `POST /api/v1/vision/cameras/{camera_id}/rotate-token` (`vision.manage` — issues replacement single-camera `X-Vision-Edge-Token` and immediately revokes the prior hash).
- `POST /api/v1/vision/edge/ingest` (authenticates strictly via `X-Vision-Edge-Token` hashed into `app.vision_ingest_token_hash` RLS GUC — accepts anonymized `people_count`, `occupancy_snapshot`, `counter_eye`, `smart_till_check`, rejects prohibited biometric/raw-frame keys, correlates POS orders server-side without leaking café data back to edge).
- `GET /api/v1/vision/events`, `GET /api/v1/vision/reviews`, `POST /api/v1/vision/reviews/{review_id}/decision` (`vision.manage` — human-in-the-loop review decisions with mandatory notes and audit logging).

## Implemented Endpoints (Phase 12 — Subscriptions, Backend Entitlements & Verified Webhooks)
- `GET /api/v1/billing/plans` — Public catalog of 6 commercial tiers (monthly MAD prices excluding VAT; `enterprise` is `on_request`) and payment provider readiness (`manual_invoice`, `cmi_morocco`, `payzone_morocco`, `stripe`).
- `GET /api/v1/billing/subscription` (`org.read`) — Active subscription state, backend-enforced entitlements, live resource usage meters (branches, employees, monthly AI requests, cameras, storage MB), and data-preservation policy.
- `POST /api/v1/billing/subscription/plan` (`billing.manage`) — Idempotent plan tier & optional add-on switch immediately updating live backend quotas.
- `POST /api/v1/billing/checkout` (`billing.manage`) — Idempotent tokenized checkout initiation (honestly returning `provider_unconfigured` until approved CMI / Payzone / Stripe credentials are configured).
- `POST /api/v1/billing/subscription/lifecycle` (`billing.manage`) — Grace-period / suspension / reactivation transitions strictly preserving 100% of business data (`data_preservation_locked = TRUE`).
- `GET /api/v1/billing/events` (`billing.manage`) — Immutable append-only billing & webhook audit ledger.
- `POST /api/v1/billing/webhooks` — HMAC-SHA256 signed (`X-Billing-Signature`), idempotent payment provider webhook handler strictly rejecting raw payment card fields (`pan`/`card_number`/`cvv`).
