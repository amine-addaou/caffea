"""Phase 4: Cafe operations tables (products, categories, tables, QR codes, orders, reservations).

Revision ID: 20261225_0003
Revises: 20261225_0002
Create Date: 2026-12-25 23:55:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0003"
down_revision: str | Sequence[str] | None = "20261225_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Public read GUC helpers (strictly scoped to single active slug / QR hash / tracking hash)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_public_org_slug()
        RETURNS text LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.public_org_slug', true), '');
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_public_qr_token_hash()
        RETURNS text LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.public_qr_token_hash', true), '');
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_order_tracking_token_hash()
        RETURNS text LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.order_tracking_token_hash', true), '');
        $$
        """
    )

    # Allow strictly scoped public lookup of active cafe slug for Digital Menu
    op.execute(
        """
        CREATE POLICY organizations_public_menu_select ON organizations
        FOR SELECT
        USING (
            status = 'active'
            AND slug = public.app_public_org_slug()
        )
        """
    )

    # 1. Product categories
    op.create_table(
        "product_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("description", sa.String(400), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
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
        sa.UniqueConstraint("organization_id", "slug", name="uq_product_categories_org_slug"),
    )
    op.create_index(
        "ix_product_categories_organization_id", "product_categories", ["organization_id"]
    )

    # 2. Products
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("product_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sku", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("image_url", sa.String(512), nullable=True),
        sa.Column(
            "ingredients",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "allergens",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "variants",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "options",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("preparation_notes", sa.String(400), nullable=True),
        sa.Column("promotion_label", sa.String(80), nullable=True),
        sa.Column("promotion_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "branch_availability",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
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
        sa.UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
        sa.CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
    )
    op.create_index("ix_products_organization_id", "products", ["organization_id"])
    op.create_index("ix_products_org_category", "products", ["organization_id", "category_id"])

    # 3. Cafe tables (floor plan)
    op.create_table(
        "cafe_tables",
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
        sa.Column("table_number", sa.String(32), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("zone", sa.String(64), nullable=False, server_default="Main Hall"),
        sa.Column("status", sa.String(24), nullable=False, server_default="available"),
        sa.Column("pos_x", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pos_y", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notes", sa.String(400), nullable=True),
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
        sa.UniqueConstraint("branch_id", "table_number", name="uq_cafe_tables_branch_num"),
        sa.CheckConstraint("capacity > 0", name="ck_cafe_tables_capacity_positive"),
    )
    op.create_index("ix_cafe_tables_organization_id", "cafe_tables", ["organization_id"])
    op.create_index("ix_cafe_tables_branch_id", "cafe_tables", ["branch_id"])

    # 4. QR codes
    op.create_table(
        "qr_codes",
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
            "table_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cafe_tables.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("order_mode", sa.String(24), nullable=False, server_default="dine_in"),
        sa.Column("public_code", sa.String(64), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("scan_count", sa.Integer(), nullable=False, server_default="0"),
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
        sa.UniqueConstraint("public_code", name="uq_qr_codes_public_code"),
        sa.UniqueConstraint("token_hash", name="uq_qr_codes_token_hash"),
    )
    op.create_index("ix_qr_codes_organization_id", "qr_codes", ["organization_id"])
    op.create_index("ix_qr_codes_branch_id", "qr_codes", ["branch_id"])
    op.create_index("ix_qr_codes_public_code", "qr_codes", ["public_code"], unique=True)
    op.create_index("ix_qr_codes_token_hash", "qr_codes", ["token_hash"], unique=True)

    # 5. Orders & Order items
    op.create_table(
        "orders",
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
            "table_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cafe_tables.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "qr_code_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("qr_codes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("order_number", sa.String(40), nullable=False),
        sa.Column("order_mode", sa.String(24), nullable=False, server_default="dine_in"),
        sa.Column("source", sa.String(24), nullable=False, server_default="qr_menu"),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column(
            "payment_method", sa.String(32), nullable=False, server_default="pay_at_counter"
        ),
        sa.Column("payment_status", sa.String(24), nullable=False, server_default="unpaid"),
        sa.Column("customer_name", sa.String(120), nullable=True),
        sa.Column("customer_notes", sa.String(500), nullable=True),
        sa.Column("subtotal_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("tracking_token_hash", sa.String(64), nullable=False),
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
        sa.UniqueConstraint("organization_id", "order_number", name="uq_orders_org_number"),
        sa.UniqueConstraint("tracking_token_hash", name="uq_orders_tracking_token_hash"),
    )
    op.create_index("ix_orders_organization_id", "orders", ["organization_id"])
    op.create_index("ix_orders_branch_id", "orders", ["branch_id"])
    op.create_index(
        "ix_orders_org_status_created", "orders", ["organization_id", "status", "created_at"]
    )
    op.create_index(
        "ix_orders_tracking_token_hash", "orders", ["tracking_token_hash"], unique=True
    )

    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("product_name_snapshot", sa.String(160), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("selected_variant", sa.String(80), nullable=True),
        sa.Column(
            "selected_options",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("item_notes", sa.String(300), nullable=True),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
    )
    op.create_index("ix_order_items_organization_id", "order_items", ["organization_id"])
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])

    # 6. Reservations & Walk-In Waitlist
    op.create_table(
        "reservations",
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
            "table_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cafe_tables.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("customer_name", sa.String(160), nullable=False),
        sa.Column("customer_phone", sa.String(40), nullable=True),
        sa.Column("customer_email", sa.String(320), nullable=True),
        sa.Column("party_size", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("reserved_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("is_waitlist", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("special_requests", sa.String(500), nullable=True),
        sa.Column("confirmation_code", sa.String(24), nullable=False),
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
        sa.CheckConstraint("party_size > 0", name="ck_reservations_party_size_positive"),
    )
    op.create_index("ix_reservations_organization_id", "reservations", ["organization_id"])
    op.create_index("ix_reservations_branch_id", "reservations", ["branch_id"])
    op.create_index(
        "ix_reservations_org_branch_date",
        "reservations",
        ["organization_id", "branch_id", "reserved_for"],
    )
    op.create_index("ix_reservations_confirmation_code", "reservations", ["confirmation_code"])

    # 7. Least-privilege grants for app_runtime
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    product_categories, products, cafe_tables, qr_codes,
                    orders, order_items, reservations
                TO app_runtime;
            END IF;
        END $$
        """
    )

    # 8. Enable & FORCE PostgreSQL Row-Level Security on all Phase 4 tables
    for table in ("product_categories", "products", "cafe_tables", "order_items", "reservations"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id())
            """
        )

    # qr_codes: tenant-scoped, plus exact single-token public resolution when active
    op.execute("ALTER TABLE qr_codes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE qr_codes FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY qr_codes_select_policy ON qr_codes
        FOR SELECT
        USING (
            organization_id = public.app_current_org_id()
            OR (is_active = true AND token_hash = public.app_public_qr_token_hash())
        )
        """
    )
    op.execute(
        """
        CREATE POLICY qr_codes_write_policy ON qr_codes
        FOR ALL
        USING (organization_id = public.app_current_org_id())
        WITH CHECK (organization_id = public.app_current_org_id())
        """
    )

    # orders: tenant-scoped, plus single-order status lookup by opaque tracking_token_hash
    op.execute("ALTER TABLE orders ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE orders FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY orders_select_policy ON orders
        FOR SELECT
        USING (
            organization_id = public.app_current_org_id()
            OR tracking_token_hash = public.app_order_tracking_token_hash()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY orders_write_policy ON orders
        FOR ALL
        USING (organization_id = public.app_current_org_id())
        WITH CHECK (organization_id = public.app_current_org_id())
        """
    )


def downgrade() -> None:
    for table in (
        "reservations",
        "order_items",
        "orders",
        "qr_codes",
        "cafe_tables",
        "products",
        "product_categories",
    ):
        op.drop_table(table)
    op.execute("DROP POLICY IF EXISTS organizations_public_menu_select ON organizations")
    op.execute("DROP FUNCTION IF EXISTS public.app_order_tracking_token_hash()")
    op.execute("DROP FUNCTION IF EXISTS public.app_public_qr_token_hash()")
    op.execute("DROP FUNCTION IF EXISTS public.app_public_org_slug()")
