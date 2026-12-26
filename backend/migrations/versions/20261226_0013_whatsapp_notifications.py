"""Add tenant-scoped WhatsApp consent and delivery tracking."""

import sqlalchemy as sa
from alembic import op

revision = "20261226_0013"
down_revision = "20261226_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("notification_preferences", sa.Column("whatsapp_opt_in_phone", sa.String(16)))
    op.add_column("notifications", sa.Column("whatsapp_template", sa.String(32)))
    op.add_column("notifications", sa.Column("whatsapp_provider_id", sa.String(512)))
    op.add_column("notifications", sa.Column("whatsapp_attempted_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_notifications_whatsapp_outbox",
        "notifications",
        ["organization_id", "delivery_status", "created_at"],
        postgresql_where=sa.text("channel = 'whatsapp_business'"),
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_whatsapp_outbox", table_name="notifications")
    op.drop_column("notifications", "whatsapp_attempted_at")
    op.drop_column("notifications", "whatsapp_provider_id")
    op.drop_column("notifications", "whatsapp_template")
    op.drop_column("notification_preferences", "whatsapp_opt_in_phone")
