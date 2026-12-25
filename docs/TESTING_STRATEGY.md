# Testing & Quality Assurance Strategy — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU

## Automated Verification Layers
1. **Backend Unit & ASGI Integration Tests (`backend/tests/`):** `pytest`, `pytest-asyncio`, `httpx.ASGITransport` verifying health/readiness, Argon2id/TOTP primitives, production config guardrails, log secret redaction, OWASP security headers, payload caps, RFC 7807 error safety, and PostgreSQL RLS `set_config` enforcement.
2. **Backend Static Analysis & SAST:** `ruff` (lint + security rules), `mypy --strict` (CI Linux), `bandit` (SAST).
3. **Frontend Unit & Component Tests (`frontend/tests/`):** `vitest`, `@testing-library/react`, `@testing-library/jest-dom` verifying 4-locale parity (`fr`/`en`/`ar`/`ary`), RTL rules, Darija distinctness, authorship metadata, and accessible Design System primitives.
4. **Frontend Static & Build Checks:** `tsc --noEmit`, `eslint` (Next.js 16 flat config), `next build` (standalone verification).
5. **Security & Adversarial Suites (Added Progressively Phases 2–12):**
   - Phase 2: Café A vs Café B cross-tenant IDOR/RLS penetration tests.
   - Phase 3: Full 10-point employee-removal & immediate session-revocation verification.
   - Phase 5: Supplier portal isolation & file upload fuzzing.
   - Phase 8: Multilingual (incl. Moroccan Darija) factual accuracy & prompt-injection red-team suite.
   - Phase 11: Authorized multi-lighting café vision evaluation benchmark.
   - Phase 12: Load testing & live backup restoration drill.
