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

## Planned Endpoint Groups (Phases 5–12)
- `/api/v1/inventory/*`, `/api/v1/suppliers/*`, `/api/v1/purchase-orders/*` (Phase 5)
- `/api/v1/workforce/*`, `/api/v1/equipment/*` (Phase 6)
- `/api/v1/analytics/*`, `/api/v1/reports/*` (Phase 7)
- `/api/v1/ai/*` (Phase 8)
- `/api/v1/automations/*`, `/api/v1/notifications/*` (Phase 9)
