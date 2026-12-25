# Threat Model — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Version:** 1.0 (Phase 1 Baseline — updated at every milestone)

| ID | Threat Scenario | Standard Mapping | Severity | Mitigation Status |
| :--- | :--- | :--- | :---: | :--- |
| **T-01** | Cross-tenant IDOR / BOLA (Café A reads Café B data) | OWASP A01:2025 / API1 | Critical | Phase 1: `app_runtime` (`NOBYPASSRLS`) & transaction-local `set_config` ready. Phase 2: `FORCE RLS` policies + adversarial cross-tenant test suite. |
| **T-02** | `asyncpg` connection-pool RLS context leakage | OWASP A01/A02:2025 | Critical | Phase 1: `set_config('app.current_org_id', :org_id, true)` strictly transaction-local. Phase 2: Concurrency pool interleaving test. |
| **T-03** | Zombie access after employee removal | OWASP A07:2025 | Critical | Phase 2–3: Revocable server-side sessions + org `token_version` bump + pending invite revocation in one DB transaction. |
| **T-04** | Vertical/horizontal privilege escalation & last-owner lockout | OWASP A01:2025 / API5 | High | Phase 2–3: Backend permission guards + `SELECT ... FOR UPDATE` last-owner lock. |
| **T-05** | Prompt injection & unauthorized AI actions | NIST SP 800-218A | High | Phase 8: Untrusted data delimiting, caller-scoped read/draft-only tools, mandatory human approval gates. |
| **T-06** | Public QR ordering abuse & order flooding | OWASP API4/API6 | High | Phase 4: Signed opaque QR tokens, per-IP/per-table rate limiting, payload caps. |
| **T-07** | Malicious file upload (SVG XSS, polyglots, traversal) | OWASP A05/A08:2025 | High | Phase 3/5: Private bucket, magic-byte check, UUID filenames, EXIF/script stripping, short-lived signed URLs. |
| **T-08** | Supplier lateral access to internal café data | OWASP A01:2025 / API3 | High | Phase 5: Dedicated supplier principal & supplier-scoped RLS policy. |
| **T-09** | Non-idempotent automation / webhook replay | OWASP A06/A10:2025 | High | Phase 9: `Idempotency-Key` enforcement, HMAC signature + timestamp checks, dead-letter alerts. |
| **T-10** | Supply-chain compromise & leaked secrets | OWASP A03:2025 | High | Phase 1: Lockfiles, pnpm `allowBuilds`, Bandit SAST, Gitleaks CI scan; add `pip-audit`/`pnpm audit`/`trivy` on container release. |
| **T-11** | Audit log tampering | OWASP A09:2025 | High | Phase 1: `prevent_audit_mutation()` PostgreSQL trigger created; attached to `audit_logs` (Phase 2) and `employee_removal_records` (Phase 3). |
| **T-12** | Camera privacy violation (Morocco Law 09-08 / CNDP) | Law 09-08 / CNDP | High | Phase 11: Edge-only processing, zero facial recognition, ≤ 90-day retention cap, formal CNDP legal review gate. |
