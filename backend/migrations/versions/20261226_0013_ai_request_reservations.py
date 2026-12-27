"""Reserve in-flight Assistant requests before metered work begins."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261226_0013"
down_revision = "20261226_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_request_reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_ai_request_reservations_org_expiry",
        "ai_request_reservations",
        ["organization_id", "expires_at"],
    )
    op.execute("ALTER TABLE ai_request_reservations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ai_request_reservations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY ai_request_reservations_tenant_isolation ON ai_request_reservations
        USING (organization_id = public.app_current_org_id())
        WITH CHECK (organization_id = public.app_current_org_id())
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, DELETE ON ai_request_reservations TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_table("ai_request_reservations")
