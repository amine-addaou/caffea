"""Track external POS sale provenance and prevent duplicate imports."""

import sqlalchemy as sa
from alembic import op

revision = "20261228_0017"
down_revision = "20261228_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("pos_register_ref", sa.String(64), nullable=True))
    op.add_column("orders", sa.Column("pos_external_sale_id", sa.String(96), nullable=True))
    op.add_column("orders", sa.Column("pos_import_fingerprint", sa.String(64), nullable=True))
    op.create_index(
        "uq_orders_pos_sale_ref",
        "orders",
        ["organization_id", "branch_id", "pos_register_ref", "pos_external_sale_id"],
        unique=True,
        postgresql_where=sa.text("pos_external_sale_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_orders_pos_sale_ref", table_name="orders")
    op.drop_column("orders", "pos_import_fingerprint")
    op.drop_column("orders", "pos_external_sale_id")
    op.drop_column("orders", "pos_register_ref")
