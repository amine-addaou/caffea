# Database Design — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Database Engine:** PostgreSQL 18  
**Migration Tool:** Alembic (`backend/migrations/`, async driver via `db_migrator` role)

## Implemented Foundation (Phase 1)
- **Least-Privilege Roles (`infrastructure/docker/postgres/01_init_roles.sh`):**
  - `db_migrator`: owns tables and runs Alembic migrations (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`).
  - `app_runtime`: application runtime user (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`), granted DML only on application tables so PostgreSQL RLS is never bypassed.
- **Database Helpers Created at Bootstrap:**
  - `public.app_current_org_id()`: returns the transaction-local `UUID` from `current_setting('app.current_org_id', true)`.
  - `public.prevent_audit_mutation()`: reusable trigger function blocking `UPDATE` and `DELETE` on append-only audit tables (`SQLSTATE 42501`).
- **ORM Base & Mixins (`backend/app/database/base.py`):**
  - Deterministic constraint naming convention (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`).
  - `UUIDPrimaryKeyMixin`, `TimestampMixin` (UTC `TIMESTAMPTZ`), `TenantOwnedMixin` (`organization_id UUID NOT NULL`).

## Planned Domain Migrations (Phases 2–12)
- **Phase 2:** `users`, `sessions`, `mfa_credentials`, `organizations`, `branches`, `roles`, `permissions`, `role_permissions`, `organization_memberships`, `audit_logs`, `file_metadata`.
- **Phase 3:** `employee_profiles`, `employee_invitations`, `employee_removal_records`.
- **Phase 4:** `product_categories`, `products`, `product_variants`, `menus`, `menu_items`, `tables`, `qr_codes`, `customers`, `reservations`, `orders`, `order_items`, `payments`.
- **Phase 5:** `inventory_items`, `stock_movements`, `suppliers`, `supplier_catalogues`, `purchase_orders`, `purchase_order_items`, `deliveries`, `invoices`.
- **Phase 6:** `shifts`, `attendance_records`, `tasks`, `equipment`, `maintenance_records`.
- **Phase 7–10:** `ai_conversations`, `ai_messages`, `ai_tool_executions`, `ai_reports`, `automation_workflows`, `automation_executions`, `notifications`, `integrations`.
- **Phase 11–12:** `camera_devices`, `vision_events`, `subscriptions`, `subscription_entitlements`, `billing_events`.

## Data Integrity Standards
- All monetary columns use `NUMERIC(12, 2)` paired with ISO-4217 currency code (never floating point).
- Historical orders, invoices, payments, and audit logs use `ON DELETE RESTRICT` so employee removal never destroys financial or legal records.
