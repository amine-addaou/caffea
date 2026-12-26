# Project Progress Log — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU

## December 2026 — Phase 0 (Discovery & Architecture)
- Audited empty workspace (`c:\Users\PC\Desktop\IA cafe`) and local Windows 11 toolchain.
- Verified late-2026 stable framework versions, security standards (OWASP Top 10:2025, ASVS v5.0.0, API Top 10:2023, NIST CSF 2.0, SSDF v1.2), Morocco payment/CNDP context, and commercial CV licensing.
- Analyzed uploaded visual reference video frame-by-frame to define an elevated luxury hospitality editorial aesthetic.

## December 2026 — Phase 1 (Foundation & Design System)
- Initialized Git repository (`main`) and monorepo layout (`frontend/`, `backend/`, `infrastructure/docker/`, `docs/`, `.github/workflows/`).
- Created Docker Compose (`postgres:18-alpine`, `valkey:8-alpine`, optional `minio`), non-root multi-stage Dockerfiles, and PostgreSQL least-privilege role bootstrap (`db_migrator` + non-superuser `app_runtime` with `NOBYPASSRLS` + RLS helpers + append-only audit trigger).
- Implemented FastAPI backend foundation (typed settings with production guardrails, redacted JSON logging, RFC 7807 errors, OWASP headers, Argon2id & TOTP primitives, transaction-local RLS session manager, Alembic async config, health/readiness/meta endpoints, 16 passing automated tests, `ruff` + `bandit` clean).
- Implemented Next.js 16 + React 19 + Tailwind CSS v4 frontend with native 4-locale `next-intl` (`fr`, `en`, `ar`, `ary` Moroccan Darija) and full RTL support, bespoke studio-generated 3-chapter editorial hero landing page, Owner Intelligence Center preview shell with RTL-aware Recharts visualization, Design System Gallery, and Vitest test suite.
- Configured GitHub Actions CI pipeline (`.github/workflows/ci.yml`) and complete initial documentation set.

## December 2026 — Phase 2 (Security, Identity, Multi-Tenancy & PostgreSQL RLS)
- Authored and executed Alembic migration `20261225_0001` on live PostgreSQL 18 creating 11 core tables (`users`, `auth_tokens`, `sessions`, `organizations`, `branches`, `permissions`, `roles`, `role_permissions`, `organization_memberships`, `membership_branches`, `audit_logs`), seeding 37 granular permissions, enabling `FORCE ROW LEVEL SECURITY` across all tenant tables, restricting `app_runtime` to `SELECT, INSERT` on `audit_logs`, and attaching `trg_audit_logs_immutable`.
- Implemented full backend authentication, single-use hashed email verification, Argon2id login with lockout & sliding-window rate limiting (Valkey + memory fallback), HttpOnly revocable sessions with double-submit `X-CSRF-Token`, encrypted TOTP MFA + single-use recovery codes, step-up re-authentication, password recovery revoking all active sessions, multi-organization switching, café profile + zero-camera equipment onboarding questionnaire, branches, 9 seeded system roles, granular backend RBAC guards, and append-only audit log API.
- Verified end-to-end against live PostgreSQL 18 with adversarial cross-tenant isolation tests (Café A vs Café B), direct SQL RLS proof, append-only `UPDATE`/`DELETE` audit rejection, RBAC `403` enforcement, and `mypy --strict` across all 40 backend files.
- Implemented multilingual (FR/EN/AR/Darija + RTL) frontend routes `/register`, `/login` (with MFA + password recovery), `/onboarding` (4-step wizard with zero-hardware equipment defaults), and authenticated live Dashboard panels (org switcher, branch creator, MFA setup, live append-only audit trail).

## December 2026 — Phase 3 (Employee Management & Mandatory-Justification Removal)
- Authored and executed Alembic migration `20261225_0002` adding `file_metadata`, `employee_profiles`, `employee_invitations`, and append-only `employee_removal_records` (with `CHECK (char_length(btrim(justification_text)) >= 12)`, `FORCE ROW LEVEL SECURITY`, `app_invite_token_hash()` RLS helper, and `trg_employee_removal_records_immutable` trigger).
- Implemented employee directory (with or without login accounts), magic-byte validated private employee photo uploads/downloads (rejecting SVG/XSS & traversal), single-use signed invitations with privilege-ceiling enforcement, suspension/reactivation, and the full **Remove Employee** workflow (mandatory written justification, step-up re-authentication, last-active-owner `FOR UPDATE` lock, self-removal prevention, immediate org-scoped session & invite revocation, multi-org global-user preservation, historical data integrity, and confidential `employee_removal_records` history).
- Implemented multilingual (FR/EN/AR/Darija + RTL) `/employees` management workspace (directory, photo upload, invitations, secure mandatory-justification Remove Employee modal, confidential removal history) and `/invitations/accept`.

## December 2026 — Phase 4 (Café Operations: Catalogue, Digital Menu, QR Ordering, Floor Plan & Reservations)
- Authored and executed Alembic migration `20261225_0003` on live PostgreSQL 18 adding 7 tenant-isolated operational tables (`product_categories`, `products`, `cafe_tables`, `qr_codes`, `orders`, `order_items`, `reservations`) with `FORCE ROW LEVEL SECURITY` and scoped public lookup GUC helpers (`app_public_org_slug()`, `app_public_qr_token_hash()`, `app_order_tracking_token_hash()`).
- Implemented full backend operations services & REST endpoints: product categories, product catalogue (variants, options, allergens, ingredients, promotions, branch availability), UTF-8 CSV bulk import with detailed row-level error reporting, interactive floor-plan table management, opaque signed QR codes, deterministic server-priced QR & staff ordering (preventing client price manipulation), opaque order status tracking without PII leakage, and customer + staff reservations & walk-in waitlist.
- Verified end-to-end against live PostgreSQL 18 (21/21 passing tests including cross-tenant RLS isolation, cross-tenant IDOR `404` rejection, CSV validation, deterministic pricing + tax math, auto table occupancy transition, QR deactivation blocking, and opaque tracking), `mypy --strict` (51 source files, 0 issues), `ruff`, and `bandit`.
- Implemented multilingual (FR/EN/AR/Darija + RTL) `/operations` workspace (Catalogue & CSV Import, Live Orders Queue, Interactive Table Floor Plan & QR Codes, Reservations & Waitlist) and customer-facing `/menu/[slug]` (mobile-first Digital Menu, QR ordering cart, live order tracker, and table booking form).
