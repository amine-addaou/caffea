# Security Engineering Baseline — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Reference Standards:** OWASP Top 10:2025, OWASP ASVS v5.0.0 (targeting Level 2), OWASP API Security Top 10 (2023), NIST CSF 2.0, NIST SP 800-218 Rev. 1 (SSDF v1.2) & SP 800-218A.  
*(Standards guide internal engineering controls; no formal external certification is claimed.)*

## Implemented Controls (Phase 1)
- **Password Cryptography:** `pwdlib[argon2]` (Argon2id memory-hard hashing); `passlib` is explicitly excluded.
- **MFA & Token Primitives:** RFC 6238 TOTP (`pyotp`), 256-bit `secrets.token_urlsafe`, SHA-256 token digests, constant-time `hmac.compare_digest`.
- **Production Config Guardrails:** Startup fails fast if placeholder `CHANGE_ME` secrets, wildcard CORS, or insecure session cookies are configured in `staging` or `production`. OpenAPI docs are disabled in `staging`/`production`.
- **HTTP Hardening:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store` on `/api/`, HSTS in staging/production, explicit CORS allowlist, `TrustedHostMiddleware`, and configurable request body size cap (`413 Content Too Large`).
- **Safe Error & Log Hygiene:** RFC 7807 Problem Details responses never expose stack traces; structured JSON logs automatically redact passwords, tokens, authorization headers, cookies, and API keys.
- **Database Least Privilege:** Separate `db_migrator` and non-superuser `app_runtime` (`NOBYPASSRLS`) roles plus transaction-local RLS context helper and append-only audit mutation trigger.
- **Container & Supply-Chain Security:** Non-root multi-stage Docker images, `read_only: true`, `no-new-privileges:true`, pinned lockfiles (`uv.lock`, `pnpm-lock.yaml`), explicit `pnpm-workspace.yaml` `allowBuilds`, Bandit SAST, and Gitleaks secret scanning in CI.

## Planned Security Milestones
- **Phase 2:** Revocable server-side sessions, CSRF protection, login rate limits, MFA enrollment, full RBAC + RLS cross-tenant adversarial test suite.
- **Phase 3:** Step-up re-authentication, mandatory-justification employee removal, atomic session/invite revocation, last-owner protection.
- **Phase 5:** Private object storage MIME/magic-byte validation, image re-encoding, short-lived signed URLs, strict supplier portal isolation.
- **Phase 8–9:** AI prompt-injection delimiting, allowlisted deterministic tools, human approval gates, idempotent webhooks & automation retries.
