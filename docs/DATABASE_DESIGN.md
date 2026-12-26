# Database Design — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Database Engine:** PostgreSQL 18  
**Migration Tool:** Alembic (`backend/migrations/`, async driver via `db_migrator` role)

## Implemented Schema & Migrations (Phases 1–12 — 57 Application Tables Live on PostgreSQL 18)
- **Least-Privilege Roles (`infrastructure/docker/postgres/01_init_roles.sh`):**
  - `db_migrator`: owns tables and runs Alembic migrations (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`).
  - `app_runtime`: application runtime user (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`), granted DML only on application tables (and strictly `SELECT, INSERT` on append-only tables `audit_logs`, `employee_removal_records`, `stock_movements`, `business_reports`, `ai_tool_executions`, `loyalty_transactions`, `vision_events`, and `billing_events`) so PostgreSQL RLS is never bypassed.
- **Database RLS & Integrity Helpers:**
  - `public.app_current_org_id()`, `public.app_current_user_id()`, `public.app_invite_token_hash()`, `public.app_public_org_slug()`, `public.app_public_qr_token_hash()`, `public.app_order_tracking_token_hash()`, `public.app_current_supplier_id()`, `public.app_supplier_invite_token_hash()`, `public.app_vision_ingest_token_hash()`.
  - `public.prevent_audit_mutation()`: trigger function blocking `UPDATE` and `DELETE` on append-only tables (`audit_logs`, `employee_removal_records`, `stock_movements`, `ai_tool_executions`, `loyalty_transactions`, `vision_events`, `billing_events`, `SQLSTATE 42501`).
- **ORM Base & Mixins (`backend/app/database/base.py`):**
  - Deterministic constraint naming convention (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`).
  - `UUIDPrimaryKeyMixin`, `TimestampMixin` (UTC `TIMESTAMPTZ`), `TenantOwnedMixin` (`organization_id UUID NOT NULL`).
- **Migration `20261225_0001` (Phase 2 — 11 tables):** `users`, `auth_tokens`, `sessions`, `organizations`, `branches`, `permissions` (37 seeded), `roles` (9 system templates), `role_permissions`, `organization_memberships`, `membership_branches`, `audit_logs`.
- **Migration `20261225_0002` (Phase 3 — 4 tables):** `file_metadata`, `employee_profiles`, `employee_invitations`, `employee_removal_records` (`CHECK (char_length(btrim(justification_text)) >= 12)` + immutable trigger).
- **Migration `20261225_0003` (Phase 4 — 7 tables):** `product_categories`, `products`, `cafe_tables`, `qr_codes`, `orders`, `order_items`, `reservations` (all with `FORCE ROW LEVEL SECURITY` and `NUMERIC(12, 2)` monetary fields).
- **Migration `20261225_0004` (Phase 5 — 10 tables):** `suppliers`, `supplier_portal_access`, `inventory_items`, `stock_movements` (append-only immutable), `supplier_catalogue_items`, `purchase_orders`, `purchase_order_items`, `deliveries`, `supplier_invoices`, `supplier_messages` (all with `FORCE ROW LEVEL SECURITY` and dual-boundary supplier isolation).
- **Migration `20261225_0005` (Phase 6 — 6 tables):** `workforce_shifts`, `attendance_records`, `workforce_tasks`, `shift_handovers`, `equipment_assets`, `maintenance_records` (all with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0006` (Phase 7 — 1 table):** `business_reports` (append-only `SELECT, INSERT` historical BI/financial snapshots with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0007` (Phase 8 — 4 tables):** `ai_conversations`, `ai_messages`, `ai_tool_executions` (append-only immutable via `trg_ai_tool_executions_immutable`), `ai_usage_ledger` (all with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0008` (Phase 9 — 4 tables):** `automation_workflows`, `automation_executions` (unique `(organization_id, idempotency_key)`), `notification_preferences`, `notifications` (all with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0009` (Phase 10 — 4 tables):** `customers`, `loyalty_transactions` (append-only immutable via `trg_loyalty_transactions_immutable` + `SELECT, INSERT` only for `app_runtime`), `customer_feedback` (with scoped `app_public_org_slug()` insert policy), `marketing_campaigns` (all with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0010` (Phase 11 — 3 tables):** `camera_devices` (`CHECK (facial_recognition_disabled = TRUE)`, `CHECK (retention_days BETWEEN 0 AND 90)`, Fernet-encrypted RTSP, single-camera `app_vision_ingest_token_hash()` RLS policy), `vision_events` (append-only immutable via `trg_vision_events_immutable` + `SELECT, INSERT` only for `app_runtime`), `vision_alert_reviews` (all with `FORCE ROW LEVEL SECURITY`).
- **Migration `20261225_0011` (Phase 12 — 3 tables):** `subscriptions` (`CHECK (data_preservation_locked = TRUE)`), `subscription_entitlements` (backend-enforced quotas), `billing_events` (append-only immutable via `trg_billing_events_immutable` + unique `(organization_id, idempotency_key)` + `SELECT, INSERT` only for `app_runtime`; all with `FORCE ROW LEVEL SECURITY`).

## Verification Status
- Verified live on PostgreSQL 18 via Alembic + isolated backup/restore parity drill (`58` total tables including `alembic_version`, `53` `FORCE ROW LEVEL SECURITY` tables, `64` RLS policies).

## Data Integrity Standards
- All monetary columns use `NUMERIC(12, 2)` paired with ISO-4217 currency code (never floating point).
- Historical orders, invoices, payments, and audit logs use `ON DELETE RESTRICT` so employee removal never destroys financial or legal records.
