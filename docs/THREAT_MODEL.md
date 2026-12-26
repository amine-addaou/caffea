# Threat Model — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Version:** 2.0 (Phases 0–12 Verified Baseline)

| ID | Threat Scenario | Standard Mapping | Severity | Mitigation Status |
| :--- | :--- | :--- | :---: | :--- |
| **T-01** | Cross-tenant IDOR / BOLA (Café A reads Café B data) | OWASP A01:2025 / API1 | Critical | **Verified (Phases 2–12):** `app_runtime` (`NOBYPASSRLS`), 53 `FORCE RLS` tables, 64 RLS policies, and adversarial cross-tenant pytest suites across every domain. |
| **T-02** | `asyncpg` connection-pool RLS context leakage | OWASP A01/A02:2025 | Critical | **Verified:** Transaction-local `set_config(..., true)` strictly resets at transaction boundary across pooled connections. |
| **T-03** | Zombie access after employee removal | OWASP A07:2025 | Critical | **Verified (Phase 3):** Step-up gated removal revokes org membership, active sessions, and pending invitations in one DB transaction while preserving multi-org user & history. |
| **T-04** | Vertical/horizontal privilege escalation & last-owner lockout | OWASP A01:2025 / API5 | High | **Verified (Phases 2–12):** 37 granular backend RBAC guards + `SELECT ... FOR UPDATE` last-owner lock + privilege-ceiling invitation enforcement. |
| **T-05** | Prompt injection & unauthorized AI actions | NIST SP 800-218A | High | **Verified (Phase 8):** Prompt-injection screening, `<untrusted_data>` wrapping, caller-scoped read/draft-only tools, append-only `ai_tool_executions`, zero autonomous mutations. |
| **T-06** | Public QR ordering / price tampering | OWASP API4/API6 | High | **Verified (Phase 4):** Signed opaque hashed QR & tracking tokens via RLS GUCs, deterministic server-side pricing/tax calculation, zero PII in tracking. |
| **T-07** | Malicious file upload (SVG XSS, polyglots, traversal) | OWASP A05/A08:2025 | High | **Verified (Phases 3/5/6):** Private object storage, magic-byte validation (JPEG/PNG/WebP/PDF), UUID filenames, strict tenant/permission stream guards. |
| **T-08** | Supplier lateral access to internal café data | OWASP A01:2025 / API3 | High | **Verified (Phase 5):** `supplier_scoped_session` clears `app.current_org_id` and enforces `app_current_supplier_id()` RLS; proven zero internal café access. |
| **T-09** | Non-idempotent automation / billing webhook replay | OWASP A06/A10:2025 | High | **Verified (Phases 9 & 12):** Unique `(organization_id, idempotency_key)` on `automation_executions` and `billing_events`, plus HMAC-SHA256 `X-Billing-Signature` verification. |
| **T-10** | Supply-chain compromise & leaked secrets | OWASP A03:2025 | High | **Verified:** Pinned lockfiles, pnpm `allowBuilds`, Bandit SAST (0 findings), Gitleaks CI scan, `.env` gitignored; add container CVE scanning prior to production release. |
| **T-11** | Audit / ledger tampering | OWASP A09:2025 | High | **Verified (Phases 2–12):** `prevent_audit_mutation()` triggers + `SELECT, INSERT`-only runtime grants proven via live SQL `UPDATE`/`DELETE` rejection tests across all 7 append-only ledgers. |
| **T-12** | Camera privacy violation (Morocco Law 09-08 / CNDP) | Law 09-08 / CNDP | High | **Verified (Phase 11):** Optional zero-camera core, DB `CHECK (facial_recognition_disabled = TRUE)`, `0–90d` cap, Fernet-encrypted RTSP, CNDP/signage activation gate, human-only Smart Till Check; formal CNDP review required before live pilot. |
| **T-13** | Raw payment card exposure / subscription data loss | PCI-DSS / SaaS Continuity | High | **Verified (Phase 12):** Raw PAN/CVV fields strictly rejected (`422`), tokenized provider references only, `CHECK (data_preservation_locked = TRUE)` guarantees zero silent data deletion on expiry. |
