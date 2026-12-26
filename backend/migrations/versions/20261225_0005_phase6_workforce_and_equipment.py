"""Phase 6: Workforce scheduling, attendance, tasks, handovers, and equipment maintenance.

Revision ID: 20261225_0005
Revises: 20261225_0004
Create Date: 2026-12-26 00:25:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0005"
down_revision: str | Sequence[str] | None = "20261225_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE6_TABLES = (
    "workforce_shifts",
    "attendance_records",
    "workforce_tasks",
    "shift_handovers",
    "equipment_assets",
    "maintenance_records",
)


def upgrade() -> None:
    # 1. workforce_shifts
    op.create_table(
        "workforce_shifts",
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
            "employee_profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("shift_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("role_label", sa.String(80), nullable=False, server_default="Barista"),
        sa.Column("status", sa.String(24), nullable=False, server_default="scheduled"),
        sa.Column("notes", sa.String(400), nullable=True),
        sa.Column(
            "created_by_user_id",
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
    )
    op.create_index("ix_workforce_shifts_organization_id", "workforce_shifts", ["organization_id"])
    op.create_index("ix_workforce_shifts_branch_id", "workforce_shifts", ["branch_id"])
    op.create_index(
        "ix_workforce_shifts_employee_profile_id", "workforce_shifts", ["employee_profile_id"]
    )
    op.create_index(
        "ix_shifts_org_branch_date",
        "workforce_shifts",
        ["organization_id", "branch_id", "shift_date"],
    )
    op.create_index(
        "ix_shifts_org_employee_date",
        "workforce_shifts",
        ["organization_id", "employee_profile_id", "shift_date"],
    )

    # 2. attendance_records
    op.create_table(
        "attendance_records",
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
            "employee_profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workforce_shifts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("clock_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clock_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("break_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="clocked_in"),
        sa.Column("notes", sa.String(400), nullable=True),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("break_minutes >= 0", name="ck_attendance_break_non_negative"),
    )
    op.create_index(
        "ix_attendance_records_organization_id", "attendance_records", ["organization_id"]
    )
    op.create_index("ix_attendance_records_branch_id", "attendance_records", ["branch_id"])
    op.create_index(
        "ix_attendance_org_branch_in",
        "attendance_records",
        ["organization_id", "branch_id", "clock_in_at"],
    )
    op.create_index(
        "ix_attendance_org_employee",
        "attendance_records",
        ["organization_id", "employee_profile_id"],
    )

    # 3. workforce_tasks
    op.create_table(
        "workforce_tasks",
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
            "assigned_employee_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(32), nullable=False, server_default="opening"),
        sa.Column("priority", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "completed_by_user_id",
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
    )
    op.create_index("ix_workforce_tasks_organization_id", "workforce_tasks", ["organization_id"])
    op.create_index("ix_workforce_tasks_branch_id", "workforce_tasks", ["branch_id"])
    op.create_index(
        "ix_tasks_org_branch_status",
        "workforce_tasks",
        ["organization_id", "branch_id", "status"],
    )

    # 4. shift_handovers
    op.create_table(
        "shift_handovers",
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
            "outgoing_employee_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "incoming_employee_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("handover_date", sa.Date(), nullable=False),
        sa.Column("shift_label", sa.String(24), nullable=False, server_default="morning"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("cash_drawer_note", sa.String(400), nullable=True),
        sa.Column("stock_note", sa.String(400), nullable=True),
        sa.Column("equipment_note", sa.String(400), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "acknowledged_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_user_id",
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
    )
    op.create_index("ix_shift_handovers_organization_id", "shift_handovers", ["organization_id"])
    op.create_index("ix_shift_handovers_branch_id", "shift_handovers", ["branch_id"])
    op.create_index(
        "ix_handovers_org_branch_date",
        "shift_handovers",
        ["organization_id", "branch_id", "handover_date"],
    )

    # 5. equipment_assets
    op.create_table(
        "equipment_assets",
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
        sa.Column("asset_code", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column(
            "equipment_type", sa.String(40), nullable=False, server_default="espresso_machine"
        ),
        sa.Column("brand", sa.String(100), nullable=True),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("serial_number", sa.String(120), nullable=True),
        sa.Column(
            "photo_file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("file_metadata.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("warranty_expires_on", sa.Date(), nullable=True),
        sa.Column("location_in_branch", sa.String(120), nullable=True),
        sa.Column("maintenance_interval_days", sa.Integer(), nullable=True),
        sa.Column("last_maintenance_date", sa.Date(), nullable=True),
        sa.Column("next_maintenance_due", sa.Date(), nullable=True),
        sa.Column("service_provider_name", sa.String(160), nullable=True),
        sa.Column("service_provider_phone", sa.String(40), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="operational"),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("organization_id", "asset_code", name="uq_equipment_org_code"),
        sa.CheckConstraint(
            "maintenance_interval_days IS NULL OR maintenance_interval_days >= 1",
            name="ck_equipment_interval_positive",
        ),
    )
    op.create_index("ix_equipment_assets_organization_id", "equipment_assets", ["organization_id"])
    op.create_index("ix_equipment_assets_branch_id", "equipment_assets", ["branch_id"])
    op.create_index(
        "ix_equipment_org_branch_status",
        "equipment_assets",
        ["organization_id", "branch_id", "status"],
    )

    # 6. maintenance_records
    op.create_table(
        "maintenance_records",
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
            "equipment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("equipment_assets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("record_type", sa.String(24), nullable=False, server_default="preventive"),
        sa.Column("severity", sa.String(16), nullable=False, server_default="low"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("performed_by", sa.String(160), nullable=True),
        sa.Column("cost_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="MAD"),
        sa.Column("scheduled_for", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "attachment_file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("file_metadata.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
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
        sa.CheckConstraint("cost_amount >= 0", name="ck_maintenance_cost_non_negative"),
    )
    op.create_index(
        "ix_maintenance_records_organization_id", "maintenance_records", ["organization_id"]
    )
    op.create_index("ix_maintenance_records_branch_id", "maintenance_records", ["branch_id"])
    op.create_index("ix_maintenance_records_equipment_id", "maintenance_records", ["equipment_id"])
    op.create_index(
        "ix_maintenance_org_equip_date",
        "maintenance_records",
        ["organization_id", "equipment_id", "created_at"],
    )
    op.create_index(
        "ix_maintenance_org_status", "maintenance_records", ["organization_id", "status"]
    )

    # Enable FORCE ROW LEVEL SECURITY strictly bound to app_current_org_id()
    for tbl in PHASE6_TABLES:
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
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    workforce_shifts,
                    attendance_records,
                    workforce_tasks,
                    shift_handovers,
                    equipment_assets,
                    maintenance_records
                TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    for tbl in reversed(PHASE6_TABLES):
        op.drop_table(tbl)
