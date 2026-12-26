"""Phase 5: Inventory, stock ledger, suppliers, restricted supplier portal, and procurement.

Revision ID: 20261225_0004
Revises: 20261225_0003
Create Date: 2026-12-26 00:10:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0004"
down_revision: str | Sequence[str] | None = "20261225_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_ONLY_TABLES = ("inventory_items", "stock_movements")
SUPPLIER_SHARED_TABLES = (
    "suppliers",
    "supplier_catalogue_items",
    "purchase_orders",
    "purchase_order_items",
    "deliveries",
    "supplier_invoices",
    "supplier_messages",
)
ALL_PHASE5_TABLES = TENANT_ONLY_TABLES + SUPPLIER_SHARED_TABLES + ("supplier_portal_access",)


def upgrade() -> None:
    # Transaction-local GUC helpers strictly for restricted Supplier Portal isolation
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_current_supplier_id()
        RETURNS uuid LANGUAGE sql STABLE AS $fn$
            SELECT NULLIF(current_setting('app.current_supplier_id', true), '')::uuid;
        $fn$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_supplier_invite_token_hash()
        RETURNS text LANGUAGE sql STABLE AS $fn$
            SELECT NULLIF(current_setting('app.supplier_invite_token_hash', true), '');
        $fn$;
        """
    )

    # 1. suppliers
    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("supplier_code", sa.String(40), nullable=False),
        sa.Column("company_name", sa.String(180), nullable=False),
        sa.Column("contact_name", sa.String(160), nullable=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("phone_number", sa.String(40), nullable=True),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("tax_identifier", sa.String(64), nullable=True),
        sa.Column("payment_terms", sa.String(64), nullable=False, server_default="Net 30"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("portal_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("organization_id", "supplier_code", name="uq_suppliers_org_code"),
    )
    op.create_index("ix_suppliers_organization_id", "suppliers", ["organization_id"])
    op.create_index("ix_suppliers_org_active", "suppliers", ["organization_id", "is_active"])

    # 2. supplier_portal_access
    op.create_table(
        "supplier_portal_access",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("contact_email", sa.String(320), nullable=False),
        sa.Column("contact_name", sa.String(160), nullable=True),
        sa.Column("cafe_display_name", sa.String(160), nullable=False, server_default=""),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_supplier_portal_access_organization_id", "supplier_portal_access", ["organization_id"]
    )
    op.create_index(
        "ix_supplier_portal_access_supplier_id", "supplier_portal_access", ["supplier_id"]
    )
    op.create_index("ix_supplier_portal_access_user_id", "supplier_portal_access", ["user_id"])
    op.create_index(
        "ix_supplier_portal_access_token_hash",
        "supplier_portal_access",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_supplier_portal_access_org_sup",
        "supplier_portal_access",
        ["organization_id", "supplier_id"],
    )
    op.create_index(
        "ix_supplier_portal_access_user_status",
        "supplier_portal_access",
        ["user_id", "status"],
    )

    # 3. inventory_items
    op.create_table(
        "inventory_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "linked_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "preferred_supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sku", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("category", sa.String(64), nullable=False, server_default="coffee_beans"),
        sa.Column("item_type", sa.String(24), nullable=False, server_default="ingredient"),
        sa.Column("unit", sa.String(24), nullable=False, server_default="kg"),
        sa.Column("current_quantity", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("min_stock_level", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("reorder_quantity", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("expiration_date", sa.Date(), nullable=True),
        sa.Column("storage_location", sa.String(120), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "organization_id", "branch_id", "sku", name="uq_inventory_org_branch_sku"
        ),
        sa.CheckConstraint("current_quantity >= 0", name="ck_inventory_qty_non_negative"),
        sa.CheckConstraint("min_stock_level >= 0", name="ck_inventory_min_non_negative"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_inventory_cost_non_negative"),
    )
    op.create_index("ix_inventory_items_organization_id", "inventory_items", ["organization_id"])
    op.create_index("ix_inventory_items_branch_id", "inventory_items", ["branch_id"])
    op.create_index("ix_inventory_org_branch", "inventory_items", ["organization_id", "branch_id"])

    # 4. stock_movements (append-only ledger)
    op.create_table(
        "stock_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "inventory_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_items.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("movement_type", sa.String(32), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(12, 3), nullable=False),
        sa.Column("quantity_before", sa.Numeric(12, 3), nullable=False),
        sa.Column("quantity_after", sa.Numeric(12, 3), nullable=False),
        sa.Column("unit_cost_snapshot", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("reference_type", sa.String(48), nullable=True),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "related_branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("unusual_change_flag", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_stock_movements_organization_id", "stock_movements", ["organization_id"])
    op.create_index("ix_stock_movements_branch_id", "stock_movements", ["branch_id"])
    op.create_index(
        "ix_stock_movements_inventory_item_id", "stock_movements", ["inventory_item_id"]
    )
    op.create_index(
        "ix_stock_movements_org_item_time",
        "stock_movements",
        ["organization_id", "inventory_item_id", "created_at"],
    )
    op.create_index(
        "ix_stock_movements_org_branch_type",
        "stock_movements",
        ["organization_id", "branch_id", "movement_type"],
    )

    # 5. supplier_catalogue_items
    op.create_table(
        "supplier_catalogue_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "inventory_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("supplier_sku", sa.String(64), nullable=False),
        sa.Column("item_name", sa.String(160), nullable=False),
        sa.Column("unit", sa.String(24), nullable=False, server_default="kg"),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("min_order_quantity", sa.Numeric(12, 3), nullable=False, server_default="1.000"),
        sa.Column("lead_time_days", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.String(400), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("supplier_id", "supplier_sku", name="uq_supplier_cat_sup_sku"),
        sa.CheckConstraint("unit_price >= 0", name="ck_supplier_cat_price_non_negative"),
    )
    op.create_index(
        "ix_supplier_catalogue_items_organization_id",
        "supplier_catalogue_items",
        ["organization_id"],
    )
    op.create_index(
        "ix_supplier_catalogue_items_supplier_id", "supplier_catalogue_items", ["supplier_id"]
    )
    op.create_index(
        "ix_supplier_cat_org_sup",
        "supplier_catalogue_items",
        ["organization_id", "supplier_id"],
    )

    # 6. purchase_orders
    op.create_table(
        "purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("po_number", sa.String(40), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending_approval"),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("subtotal_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approval_notes", sa.String(400), nullable=True),
        sa.Column("supplier_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "received_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("organization_id", "po_number", name="uq_po_org_number"),
        sa.CheckConstraint("total_amount >= 0", name="ck_po_total_non_negative"),
    )
    op.create_index("ix_purchase_orders_organization_id", "purchase_orders", ["organization_id"])
    op.create_index("ix_purchase_orders_branch_id", "purchase_orders", ["branch_id"])
    op.create_index("ix_purchase_orders_supplier_id", "purchase_orders", ["supplier_id"])
    op.create_index("ix_po_org_status", "purchase_orders", ["organization_id", "status"])
    op.create_index("ix_po_supplier_status", "purchase_orders", ["supplier_id", "status"])

    # 7. purchase_order_items
    op.create_table(
        "purchase_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "purchase_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "inventory_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "supplier_catalogue_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("supplier_catalogue_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("item_name", sa.String(160), nullable=False),
        sa.Column("unit", sa.String(24), nullable=False, server_default="kg"),
        sa.Column("quantity_ordered", sa.Numeric(12, 3), nullable=False),
        sa.Column("quantity_received", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("quantity_ordered > 0", name="ck_po_item_qty_positive"),
        sa.CheckConstraint("quantity_received >= 0", name="ck_po_item_received_non_negative"),
    )
    op.create_index(
        "ix_purchase_order_items_organization_id", "purchase_order_items", ["organization_id"]
    )
    op.create_index("ix_purchase_order_items_supplier_id", "purchase_order_items", ["supplier_id"])
    op.create_index("ix_po_items_po", "purchase_order_items", ["purchase_order_id"])

    # 8. deliveries
    op.create_table(
        "deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "purchase_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("tracking_reference", sa.String(120), nullable=True),
        sa.Column("carrier_name", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="scheduled"),
        sa.Column("estimated_arrival", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivery_notes", sa.String(500), nullable=True),
        sa.Column(
            "updated_by_actor_type", sa.String(24), nullable=False, server_default="cafe_staff"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_deliveries_organization_id", "deliveries", ["organization_id"])
    op.create_index("ix_deliveries_supplier_id", "deliveries", ["supplier_id"])
    op.create_index("ix_deliveries_org_po", "deliveries", ["organization_id", "purchase_order_id"])
    op.create_index("ix_deliveries_supplier", "deliveries", ["supplier_id", "status"])

    # 9. supplier_invoices
    op.create_table(
        "supplier_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "purchase_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchase_orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("invoice_number", sa.String(64), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("file_metadata.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column(
            "submitted_by_actor_type", sa.String(24), nullable=False, server_default="cafe_staff"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("supplier_id", "invoice_number", name="uq_invoices_supplier_number"),
        sa.CheckConstraint("amount >= 0", name="ck_supplier_invoice_amount_non_negative"),
    )
    op.create_index(
        "ix_supplier_invoices_organization_id", "supplier_invoices", ["organization_id"]
    )
    op.create_index("ix_supplier_invoices_supplier_id", "supplier_invoices", ["supplier_id"])
    op.create_index(
        "ix_supplier_invoices_org_status", "supplier_invoices", ["organization_id", "status"]
    )

    # 10. supplier_messages
    op.create_table(
        "supplier_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "purchase_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("purchase_orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sender_type", sa.String(24), nullable=False),
        sa.Column(
            "sender_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sender_name", sa.String(160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_supplier_messages_organization_id", "supplier_messages", ["organization_id"]
    )
    op.create_index("ix_supplier_messages_supplier_id", "supplier_messages", ["supplier_id"])
    op.create_index(
        "ix_supplier_messages_org_sup_time",
        "supplier_messages",
        ["organization_id", "supplier_id", "created_at"],
    )

    # Enable FORCE ROW LEVEL SECURITY on all 10 tables
    for tbl in ALL_PHASE5_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")

    # Strict cafe-tenant-only tables (suppliers NEVER see inventory_items or stock_movements)
    for tbl in TENANT_ONLY_TABLES:
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id());
            """
        )

    # Append-only trigger on stock_movements (financial/inventory audit integrity)
    op.execute(
        """
        CREATE TRIGGER trg_stock_movements_immutable
        BEFORE UPDATE OR DELETE ON stock_movements
        FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_mutation();
        """
    )

    # Supplier-shared tables: cafe sees org rows; supplier sees only its own supplier_id rows
    op.execute(
        """
        CREATE POLICY suppliers_tenant_or_self ON suppliers
        USING (
            organization_id = public.app_current_org_id()
            OR id = public.app_current_supplier_id()
        )
        WITH CHECK (
            organization_id = public.app_current_org_id()
            OR id = public.app_current_supplier_id()
        );
        """
    )
    for tbl in (
        "supplier_catalogue_items",
        "purchase_orders",
        "purchase_order_items",
        "deliveries",
        "supplier_invoices",
        "supplier_messages",
    ):
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_or_supplier ON {tbl}
            USING (
                organization_id = public.app_current_org_id()
                OR supplier_id = public.app_current_supplier_id()
            )
            WITH CHECK (
                organization_id = public.app_current_org_id()
                OR supplier_id = public.app_current_supplier_id()
            );
            """
        )

    # supplier_portal_access: cafe org rows, user's own active links, or invite token lookup
    op.execute(
        """
        CREATE POLICY supplier_portal_access_scoped ON supplier_portal_access
        USING (
            organization_id = public.app_current_org_id()
            OR user_id = public.app_current_user_id()
            OR token_hash = public.app_supplier_invite_token_hash()
        )
        WITH CHECK (
            organization_id = public.app_current_org_id()
            OR user_id = public.app_current_user_id()
            OR token_hash = public.app_supplier_invite_token_hash()
        );
        """
    )

    # Also allow restricted supplier to insert/select ONLY their own supplier_invoice files
    op.execute(
        """
        CREATE POLICY file_metadata_supplier_invoice_access ON file_metadata
        USING (
            category = 'supplier_invoice'
            AND public.app_current_supplier_id() IS NOT NULL
            AND (
                (
                    uploaded_by_user_id = public.app_current_user_id()
                    AND EXISTS (
                        SELECT 1 FROM suppliers s
                        WHERE s.id = public.app_current_supplier_id()
                          AND s.organization_id = file_metadata.organization_id
                    )
                )
                OR EXISTS (
                    SELECT 1 FROM supplier_invoices si
                    WHERE si.file_id = file_metadata.id
                      AND si.supplier_id = public.app_current_supplier_id()
                )
            )
        )
        WITH CHECK (
            category = 'supplier_invoice'
            AND public.app_current_supplier_id() IS NOT NULL
            AND uploaded_by_user_id = public.app_current_user_id()
            AND EXISTS (
                SELECT 1 FROM suppliers s
                WHERE s.id = public.app_current_supplier_id()
                  AND s.organization_id = file_metadata.organization_id
            )
        );
        """
    )

    # Least-privilege grants to app_runtime
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    suppliers,
                    supplier_portal_access,
                    inventory_items,
                    supplier_catalogue_items,
                    purchase_orders,
                    purchase_order_items,
                    deliveries,
                    supplier_invoices,
                    supplier_messages
                TO app_runtime;
                GRANT SELECT, INSERT ON stock_movements TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS file_metadata_supplier_invoice_access ON file_metadata;")
    op.execute("DROP TRIGGER IF EXISTS trg_stock_movements_immutable ON stock_movements;")
    for tbl in reversed(ALL_PHASE5_TABLES):
        op.drop_table(tbl)
    op.execute("DROP FUNCTION IF EXISTS public.app_supplier_invite_token_hash();")
    op.execute("DROP FUNCTION IF EXISTS public.app_current_supplier_id();")
