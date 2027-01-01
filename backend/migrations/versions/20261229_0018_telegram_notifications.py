"""Add Telegram linking to tenant-scoped notification preferences."""

import sqlalchemy as sa
from alembic import op

revision = "20261229_0018"
down_revision = "20261228_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("notification_preferences", sa.Column("telegram_chat_id", sa.BigInteger()))
    op.add_column("notification_preferences", sa.Column("telegram_link_hash", sa.String(64)))
    op.add_column(
        "notification_preferences",
        sa.Column("telegram_link_expires_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_column("notification_preferences", "telegram_link_expires_at")
    op.drop_column("notification_preferences", "telegram_link_hash")
    op.drop_column("notification_preferences", "telegram_chat_id")
