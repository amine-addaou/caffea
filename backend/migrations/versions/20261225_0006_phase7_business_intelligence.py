"""Phase 7: Persisted business intelligence & historical report snapshots with RLS.

Revision ID: 20261225_0006
Revises: 20261225_0005
Create Date: 2026-12-26 00:35:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0006"
down_revision: str | Sequence[str] | None = "20261225_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "business_reports",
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
            sa.ForeignKey("branches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("report_type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False, server_default="fr"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column(
            "data_source",
            sa.String(64),
            nullable=False,
            server_default="postgresql_live_ledger",
        ),
        sa.Column("measurement_basis", sa.String(32), nullable=False, server_default="actual"),
        sa.Column(
            "assumptions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "generated_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_business_reports_organization_id", "business_reports", ["organization_id"])
    op.create_index("ix_business_reports_branch_id", "business_reports", ["branch_id"])
    op.create_index(
        "ix_business_reports_org_type_gen",
        "business_reports",
        ["organization_id", "report_type", "generated_at"],
    )

    op.execute("ALTER TABLE business_reports ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE business_reports FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY business_reports_tenant_isolation ON business_reports
        USING (organization_id = public.app_current_org_id())
        WITH CHECK (organization_id = public.app_current_org_id());
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT ON business_reports TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("business_reports")
