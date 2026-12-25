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

## Planned Endpoint Groups (Phases 2–12)
- `/api/v1/auth/*`, `/api/v1/organizations/*`, `/api/v1/branches/*` (Phase 2)
- `/api/v1/employees/*`, `/api/v1/invitations/*` (Phase 3)
- `/api/v1/products/*`, `/api/v1/menus/*`, `/api/v1/orders/*`, `/api/v1/tables/*`, `/api/v1/reservations/*` (Phase 4)
- `/api/v1/inventory/*`, `/api/v1/suppliers/*`, `/api/v1/purchase-orders/*` (Phase 5)
- `/api/v1/workforce/*`, `/api/v1/equipment/*` (Phase 6)
- `/api/v1/analytics/*`, `/api/v1/reports/*` (Phase 7)
- `/api/v1/ai/*` (Phase 8)
- `/api/v1/automations/*`, `/api/v1/notifications/*` (Phase 9)
