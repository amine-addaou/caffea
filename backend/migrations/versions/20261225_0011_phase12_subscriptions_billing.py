"""Phase 12: Commercial subscriptions, backend entitlements, and immutable billing ledger.

Revision ID: 20261225_0011
Revises: 20261225_0010
Create Date: 2026-12-26 01:18:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0011"
down_revision: str | Sequence[str] | None = "20261225_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE12_TABLES = (
    "subscriptions",
    "subscription_entitlements",
    "billing_events",
)


def upgrade() -> None:
    # 1. subscriptions
    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("plan_code", sa.String(32), nullable=False, server_default="trial"),
        sa.Column("status", sa.String(24), nullable=False, server_default="trialing"),
        sa.Column("billing_cycle", sa.String(16), nullable=False, server_default="monthly"),
        sa.Column(
            "payment_provider", sa.String(32), nullable=False, server_default="manual_invoice"
        ),
        sa.Column("external_customer_ref", sa.String(120), nullable=True),
        sa.Column("external_subscription_ref", sa.String(120), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_period_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "data_preservation_locked", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "addon_modules",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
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
        sa.UniqueConstraint("organization_id", name="uq_subscriptions_organization_id"),
        sa.CheckConstraint(
            "data_preservation_locked = TRUE",
            name="ck_subscriptions_data_preservation_locked",
        ),
    )
    op.create_index("ix_subscriptions_organization_id", "subscriptions", ["organization_id"])
    op.create_index("ix_subscriptions_status", "subscriptions", ["status"])

    # 2. subscription_entitlements
    op.create_table(
        "subscription_entitlements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("max_branches", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("max_employees", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("monthly_ai_requests", sa.Integer(), nullable=False, server_default="200"),
        sa.Column("max_camera_channels", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("storage_mb", sa.Integer(), nullable=False, server_default="500"),
        sa.Column("report_history_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("monthly_messages_quota", sa.Integer(), nullable=False, server_default="500"),
        sa.Column(
            "smart_vision_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "supplier_portal_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "automations_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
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
        sa.UniqueConstraint("organization_id", name="uq_subscription_entitlements_org"),
        sa.UniqueConstraint("subscription_id", name="uq_subscription_entitlements_sub"),
        sa.CheckConstraint("max_branches >= 1", name="ck_entitlements_max_branches"),
        sa.CheckConstraint("max_employees >= 1", name="ck_entitlements_max_employees"),
        sa.CheckConstraint("monthly_ai_requests >= 0", name="ck_entitlements_ai_quota"),
        sa.CheckConstraint("max_camera_channels >= 0", name="ck_entitlements_cameras"),
        sa.CheckConstraint("storage_mb >= 100", name="ck_entitlements_storage"),
        sa.CheckConstraint("report_history_days >= 30", name="ck_entitlements_report_days"),
        sa.CheckConstraint("monthly_messages_quota >= 0", name="ck_entitlements_messages"),
    )
    op.create_index(
        "ix_subscription_entitlements_organization_id",
        "subscription_entitlements",
        ["organization_id"],
    )

    # 3. billing_events (append-only immutable billing & webhook ledger)
    op.create_table(
        "billing_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("status", sa.String(24), nullable=False, server_default="recorded"),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "details_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_billing_events_org_idempotency",
        ),
    )
    op.create_index("ix_billing_events_organization_id", "billing_events", ["organization_id"])
    op.create_index("ix_billing_events_subscription_id", "billing_events", ["subscription_id"])
    op.create_index(
        "ix_billing_events_org_created", "billing_events", ["organization_id", "created_at"]
    )

    for tbl in PHASE12_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id());
            """
        )

    op.execute(
        """
        CREATE TRIGGER trg_billing_events_immutable
        BEFORE UPDATE OR DELETE ON billing_events
        FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_mutation();
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    subscriptions,
                    subscription_entitlements
                TO app_runtime;
                GRANT SELECT, INSERT ON billing_events TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_billing_events_immutable ON billing_events;")
    for tbl in reversed(PHASE12_TABLES):
        op.drop_table(tbl)
