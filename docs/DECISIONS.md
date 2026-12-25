# Architecture Decision Records (ADR) — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU

## ADR-001: Modular Monolith Over Microservices
- **Decision:** Build the core SaaS as a modular monolith (Next.js frontend + FastAPI modular backend + PostgreSQL 18) with strict internal domain boundaries.
- **Rationale:** Minimizes distributed operational complexity while preserving clean module separation so AI/workers/edge vision can scale independently when load demands it.

## ADR-002: PostgreSQL 18 + Dedicated Non-Superuser `app_runtime` Role + Transaction-Local RLS
- **Decision:** Enforce separate `db_migrator` and `app_runtime` (`NOSUPERUSER NOBYPASSRLS`) roles from Phase 1 and bind `set_config('app.current_org_id', :org_id, true)` strictly per transaction.
- **Rationale:** Prevents silent RLS bypass and eliminates `asyncpg` connection-pool cross-tenant leaks.

## ADR-003: `pwdlib[argon2]` Over Deprecated `passlib`
- **Decision:** Standardize password hashing on `pwdlib[argon2]` (Argon2id).
- **Rationale:** `passlib` is unmaintained and incompatible with Python 3.13/3.14; Argon2id provides modern memory-hard protection.

## ADR-004: Valkey (BSD-3-Clause) Over Redis 8 Tri-License
- **Decision:** Use Linux Foundation Valkey 8 as the Redis-protocol-compatible cache/broker.
- **Rationale:** Drop-in compatibility with permissive BSD-3-Clause licensing and zero commercial copyleft friction.

## ADR-005: Apache-2.0 / MIT Computer Vision Stack (Future Phase 11)
- **Decision:** Standardize Phase 11 on Apache-2.0 detectors (`RF-DETR` Nano–Large or native `RT-DETR`) + MIT `ByteTrack`, excluding Ultralytics AGPL-3.0 unless an Enterprise License is explicitly approved.
- **Rationale:** Protects closed-source commercial SaaS distribution rights with zero per-deployment royalties.

## ADR-006: Editorial Hospitality Design Language (Surpassing Reference Reel)
- **Decision:** Pair a 3-chapter full-bleed color-shifting editorial landing experience (Oat Cream `#F3ECE1`, Mahogany Espresso `#4A190C`, Botanical Olive `#22311E`) with a refined Porcelain/Obsidian Owner Intelligence Center and native `fr/en/ar/ary` RTL typography (`Cormorant Garamond` + `Plus Jakarta Sans` + `IBM Plex Sans Arabic` + `JetBrains Mono`).
- **Rationale:** Delivers unmistakable commercial luxury while maintaining crisp operational readability and WCAG accessibility.
