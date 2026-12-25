"""Phase 3: Employee profiles, private file metadata, invitations, and immutable removal records.

Revision ID: 20261225_0002
Revises: 20261225_0001
Create Date: 2026-12-25 23:28:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0002"
down_revision: str | Sequence[str] | None = "20261225_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Helper GUC function for secure single-use invitation acceptance under RLS
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_invite_token_hash()
        RETURNS text LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.invite_token_hash', true), '');
        $$
        """
    )

    # 1. Tenant-scoped private file metadata
    op.create_table(
        "file_metadata",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "uploaded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("original_filename_sanitized", sa.String(160), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("storage_key", name="uq_file_metadata_storage_key"),
    )
    op.create_index("ix_file_metadata_organization_id", "file_metadata", ["organization_id"])
    op.create_index(
        "ix_file_metadata_org_category", "file_metadata", ["organization_id", "category"]
    )

    # 2. Employee profiles (usable with or without platform user accounts)
    op.create_table(
        "employee_profiles",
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
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "membership_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organization_memberships.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("employee_code", sa.String(40), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("job_title", sa.String(120), nullable=False),
        sa.Column("department", sa.String(80), nullable=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("phone_number", sa.String(40), nullable=True),
        sa.Column(
            "photo_file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("file_metadata.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("employment_status", sa.String(24), nullable=False, server_default="active"),
        sa.Column(
            "schedule",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("employment_notes", sa.Text(), nullable=True),
        sa.Column("terminated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("organization_id", "employee_code", name="uq_employees_org_code"),
    )
    op.create_index(
        "ix_employee_profiles_organization_id", "employee_profiles", ["organization_id"]
    )
    op.create_index("ix_employee_profiles_branch_id", "employee_profiles", ["branch_id"])
    op.create_index("ix_employee_profiles_user_id", "employee_profiles", ["user_id"])
    op.create_index(
        "ix_employee_profiles_org_status",
        "employee_profiles",
        ["organization_id", "employment_status"],
    )

    # 3. Single-use employee invitations
    op.create_table(
        "employee_invitations",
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
            nullable=True,
        ),
        sa.Column(
            "employee_profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "invited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "role_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("roles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("all_branches", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "allowed_branch_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "accepted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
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
        sa.UniqueConstraint("token_hash", name="uq_employee_invitations_token_hash"),
    )
    op.create_index(
        "ix_employee_invitations_organization_id", "employee_invitations", ["organization_id"]
    )
    op.create_index("ix_employee_invitations_email", "employee_invitations", ["email"])
    op.create_index(
        "ix_employee_invitations_token_hash", "employee_invitations", ["token_hash"], unique=True
    )
    op.create_index(
        "ix_employee_invitations_org_status",
        "employee_invitations",
        ["organization_id", "status"],
    )

    # 4. Append-only immutable employee removal records
    op.create_table(
        "employee_removal_records",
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
            nullable=True,
        ),
        sa.Column(
            "employee_profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("employee_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "acting_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(32), nullable=False, server_default="remove_employee"),
        sa.Column("reason_code", sa.String(48), nullable=False),
        sa.Column("justification_text", sa.Text(), nullable=False),
        sa.Column("previous_employment_status", sa.String(24), nullable=False),
        sa.Column("new_employment_status", sa.String(24), nullable=False),
        sa.Column("previous_membership_status", sa.String(24), nullable=True),
        sa.Column("new_membership_status", sa.String(24), nullable=True),
        sa.Column("revoked_sessions_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revoked_invitations_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("global_user_preserved", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "notification_dispatched", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column("step_up_verified", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "approval_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "char_length(btrim(justification_text)) >= 12",
            name="ck_employee_removal_records_justification_non_empty",
        ),
    )
    op.create_index(
        "ix_employee_removal_records_organization_id",
        "employee_removal_records",
        ["organization_id"],
    )
    op.create_index(
        "ix_employee_removal_records_employee_profile_id",
        "employee_removal_records",
        ["employee_profile_id"],
    )
    op.create_index(
        "ix_removal_records_org_created",
        "employee_removal_records",
        ["organization_id", "created_at"],
    )

    # 5. Append-only immutability trigger on employee_removal_records
    op.execute(
        """
        CREATE TRIGGER trg_employee_removal_records_immutable
        BEFORE UPDATE OR DELETE ON employee_removal_records
        FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_mutation()
        """
    )

    # 6. Least-privilege grants to app_runtime (removal records strictly SELECT + INSERT only!)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    file_metadata, employee_profiles, employee_invitations
                TO app_runtime;
                REVOKE UPDATE, DELETE ON employee_removal_records FROM app_runtime;
                GRANT SELECT, INSERT ON employee_removal_records TO app_runtime;
            END IF;
        END $$
        """
    )

    # 7. Enable & FORCE Row-Level Security on all Phase 3 tenant tables
    for table in ("file_metadata", "employee_profiles", "employee_removal_records"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id())
            """
        )

    # employee_invitations: tenant-isolated, plus exact single-use token_hash match for acceptance
    op.execute("ALTER TABLE employee_invitations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE employee_invitations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY employee_invitations_select_policy ON employee_invitations
        FOR SELECT
        USING (
            organization_id = public.app_current_org_id()
            OR token_hash = public.app_invite_token_hash()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY employee_invitations_insert_policy ON employee_invitations
        FOR INSERT
        WITH CHECK (organization_id = public.app_current_org_id())
        """
    )
    op.execute(
        """
        CREATE POLICY employee_invitations_update_policy ON employee_invitations
        FOR UPDATE
        USING (
            organization_id = public.app_current_org_id()
            OR token_hash = public.app_invite_token_hash()
        )
        WITH CHECK (
            organization_id = public.app_current_org_id()
            OR token_hash = public.app_invite_token_hash()
        )
        """
    )


def downgrade() -> None:
    for table in (
        "employee_removal_records",
        "employee_invitations",
        "employee_profiles",
        "file_metadata",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS public.app_invite_token_hash()")
