# Security Engineering Baseline — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Reference Standards:** OWASP Top 10:2025, OWASP ASVS v5.0.0 (targeting Level 2), OWASP API Security Top 10 (2023), NIST CSF 2.0, NIST SP 800-218 Rev. 1 (SSDF v1.2) & SP 800-218A.  
*(Standards guide internal engineering controls; no formal external certification is claimed.)*

## Implemented Controls (Phases 1–5)
- **Password Cryptography:** `pwdlib[argon2]` (Argon2id memory-hard hashing); `passlib` is explicitly excluded.
- **MFA, Sessions, CSRF & Token Primitives:** Encrypted RFC 6238 TOTP (`pyotp` + Fernet), 8 single-use recovery codes, 256-bit `secrets.token_urlsafe`, SHA-256 token digests, constant-time `hmac.compare_digest`, revocable `HttpOnly` sessions, double-submit `X-CSRF-Token`, account lockout (`429`), and Valkey sliding-window rate limiting.
- **Production Config Guardrails:** Startup fails fast if placeholder `CHANGE_ME` secrets, wildcard CORS, or insecure session cookies are configured in `staging` or `production`. OpenAPI docs are disabled in `staging`/`production`.
- **HTTP Hardening:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` on `/api/`, HSTS in staging/production, explicit CORS allowlist, `TrustedHostMiddleware`, and configurable request body size cap (`413 Content Too Large`).
- **Safe Error & Log Hygiene:** RFC 7807 Problem Details responses never expose stack traces; structured JSON logs automatically redact passwords, tokens, authorization headers, cookies, and API keys.
- **Database Least Privilege & Tenant Isolation:** Separate `db_migrator` and non-superuser `app_runtime` (`NOBYPASSRLS`) roles, `FORCE ROW LEVEL SECURITY` on all 32 tenant/supplier tables across Phases 1–5, append-only immutable triggers on `audit_logs`, `employee_removal_records`, and `stock_movements`, and adversarial cross-tenant RLS & IDOR tests.
- **Employee Removal & Private File Controls (Phase 3):** Step-up re-authentication, mandatory written justification (DB `CHECK` + API validation), last-active-owner lock, atomic org session/invite revocation, magic-byte JPEG/PNG/WebP upload verification (blocking SVG/XSS & path traversal), and tenant-scoped private file streaming.
- **Public Menu & QR Ordering Security (Phase 4):** Opaque hashed QR tokens and order tracking tokens scoped via transaction-local PostgreSQL RLS GUCs, deterministic server-side price/tax calculation from stored products (zero trust in client prices), and zero PII leakage on public tracking responses.
- **Restricted Supplier Portal & Procurement Security (Phase 5):** Invited supplier accounts never receive an `organization_memberships` row; `supplier_scoped_session` sets ONLY `app.current_supplier_id` + `app.current_user_id` and explicitly clears `app.current_org_id`, guaranteeing zero SQL/API visibility into internal café sales, employees, inventory, audit logs, or unrelated suppliers. Purchase orders require Owner `po.approve` separation of duties before reaching suppliers, and invoice attachments enforce PDF/JPEG/PNG/WebP magic-byte validation.
- **Container & Supply-Chain Security:** Non-root multi-stage Docker images, `read_only: true`, `no-new-privileges:true`, pinned lockfiles (`uv.lock`, `pnpm-lock.yaml`), explicit `pnpm-workspace.yaml` `allowBuilds`, Bandit SAST, and Gitleaks secret scanning in CI.

## Planned Security Milestones
- **Phase 8–9:** AI prompt-injection delimiting, allowlisted deterministic tools, human approval gates, idempotent webhooks & automation retries.
- **Phase 11–12:** Edge-first privacy-preserving vision (no facial recognition + Morocco Law 09-08 / CNDP review gate) and compliant tokenized billing provider integration.
