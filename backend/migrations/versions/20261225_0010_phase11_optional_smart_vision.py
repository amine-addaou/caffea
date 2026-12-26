"""Phase 11: Optional edge-first Smart Vision tables, RLS, and immutability.

Revision ID: 20261225_0010
Revises: 20261225_0009
Create Date: 2026-12-26 01:05:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_0010"
down_revision: str | Sequence[str] | None = "20261225_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE11_TABLES = (
    "camera_devices",
    "vision_events",
    "vision_alert_reviews",
)


def upgrade() -> None:
    # Scoped GUC helper for single-camera edge telemetry ingestion
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_vision_ingest_token_hash()
        RETURNS TEXT
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.vision_ingest_token_hash', true), '');
        $$;
        """
    )

    # 1. camera_devices
    op.create_table(
        "camera_devices",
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
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("location_label", sa.String(120), nullable=False),
        sa.Column(
            "camera_role", sa.String(32), nullable=False, server_default="multi_purpose"
        ),
        sa.Column("rtsp_url_encrypted", sa.Text(), nullable=True),
        sa.Column("rtsp_host_masked", sa.String(160), nullable=True),
        sa.Column("ingest_token_hash", sa.String(64), nullable=True, unique=True),
        sa.Column("ingest_token_prefix", sa.String(16), nullable=True),
        sa.Column(
            "zones", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "enabled_modules",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "privacy_mask_zones",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "facial_recognition_disabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "cndp_review_acknowledged",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("cndp_acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cndp_acknowledged_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("cndp_declaration_reference", sa.String(120), nullable=True),
        sa.Column(
            "public_signage_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="configured"),
        sa.Column("edge_software_version", sa.String(64), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "retention_days >= 0 AND retention_days <= 90",
            name="ck_camera_devices_retention_cap",
        ),
        sa.CheckConstraint(
            "facial_recognition_disabled = TRUE",
            name="ck_camera_devices_no_facial_recognition",
        ),
    )
    op.create_index("ix_camera_devices_organization_id", "camera_devices", ["organization_id"])
    op.create_index("ix_camera_devices_branch_id", "camera_devices", ["branch_id"])
    op.create_index(
        "ix_camera_devices_org_branch", "camera_devices", ["organization_id", "branch_id"]
    )
    op.create_index(
        "ix_camera_devices_org_status", "camera_devices", ["organization_id", "status"]
    )
    op.create_index(
        "ix_camera_devices_ingest_token_hash", "camera_devices", ["ingest_token_hash"]
    )

    # 2. vision_events (append-only anonymized telemetry)
    op.create_table(
        "vision_events",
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
            "camera_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("camera_devices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone_id", sa.String(64), nullable=True),
        sa.Column("zone_name", sa.String(120), nullable=True),
        sa.Column("people_in", sa.Integer(), nullable=True),
        sa.Column("people_out", sa.Integer(), nullable=True),
        sa.Column("occupancy_count", sa.Integer(), nullable=True),
        sa.Column("occupancy_capacity", sa.Integer(), nullable=True),
        sa.Column("counter_stage", sa.String(24), nullable=True),
        sa.Column("queue_length", sa.Integer(), nullable=True),
        sa.Column("avg_wait_seconds", sa.Integer(), nullable=True),
        sa.Column("observed_till_interactions", sa.Integer(), nullable=True),
        sa.Column("pos_orders_matched", sa.Integer(), nullable=True),
        sa.Column("discrepancy_delta", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("model_name", sa.String(80), nullable=True),
        sa.Column("edge_node_id", sa.String(80), nullable=True),
        sa.Column(
            "metadata_json",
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
        sa.CheckConstraint(
            "people_in IS NULL OR people_in >= 0", name="ck_vision_events_people_in_non_neg"
        ),
        sa.CheckConstraint(
            "people_out IS NULL OR people_out >= 0", name="ck_vision_events_people_out_non_neg"
        ),
        sa.CheckConstraint(
            "occupancy_count IS NULL OR occupancy_count >= 0",
            name="ck_vision_events_occupancy_non_neg",
        ),
        sa.CheckConstraint(
            "occupancy_capacity IS NULL OR occupancy_capacity >= 0",
            name="ck_vision_events_capacity_non_neg",
        ),
        sa.CheckConstraint(
            "queue_length IS NULL OR queue_length >= 0", name="ck_vision_events_queue_non_neg"
        ),
        sa.CheckConstraint(
            "avg_wait_seconds IS NULL OR avg_wait_seconds >= 0",
            name="ck_vision_events_wait_non_neg",
        ),
        sa.CheckConstraint(
            "observed_till_interactions IS NULL OR observed_till_interactions >= 0",
            name="ck_vision_events_till_non_neg",
        ),
        sa.CheckConstraint(
            "pos_orders_matched IS NULL OR pos_orders_matched >= 0",
            name="ck_vision_events_pos_non_neg",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_vision_events_confidence_range",
        ),
    )
    op.create_index("ix_vision_events_organization_id", "vision_events", ["organization_id"])
    op.create_index("ix_vision_events_branch_id", "vision_events", ["branch_id"])
    op.create_index("ix_vision_events_camera_id", "vision_events", ["camera_id"])
    op.create_index(
        "ix_vision_events_org_type_captured",
        "vision_events",
        ["organization_id", "event_type", "captured_at"],
    )
    op.create_index(
        "ix_vision_events_org_camera",
        "vision_events",
        ["organization_id", "camera_id", "captured_at"],
    )

    # 3. vision_alert_reviews (human-in-the-loop review queue)
    op.create_table(
        "vision_alert_reviews",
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
            "camera_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("camera_devices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vision_event_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vision_events.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("alert_type", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default="warning"),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column(
            "status", sa.String(24), nullable=False, server_default="pending_human_review"
        ),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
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
        "ix_vision_alert_reviews_organization_id", "vision_alert_reviews", ["organization_id"]
    )
    op.create_index("ix_vision_alert_reviews_branch_id", "vision_alert_reviews", ["branch_id"])
    op.create_index("ix_vision_alert_reviews_camera_id", "vision_alert_reviews", ["camera_id"])
    op.create_index(
        "ix_vision_reviews_org_status", "vision_alert_reviews", ["organization_id", "status"]
    )
    op.create_index(
        "ix_vision_reviews_org_branch", "vision_alert_reviews", ["organization_id", "branch_id"]
    )

    for tbl in PHASE11_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id());
            """
        )

    # Scoped single-camera lookup policy for edge telemetry ingest via SHA-256 token hash
    op.execute(
        """
        CREATE POLICY camera_devices_edge_token_lookup ON camera_devices
        FOR SELECT
        USING (
            ingest_token_hash IS NOT NULL
            AND ingest_token_hash = public.app_vision_ingest_token_hash()
        );
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_vision_events_immutable
        BEFORE UPDATE OR DELETE ON vision_events
        FOR EACH ROW EXECUTE FUNCTION public.prevent_audit_mutation();
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    camera_devices,
                    vision_alert_reviews
                TO app_runtime;
                GRANT SELECT, INSERT ON vision_events TO app_runtime;
                GRANT EXECUTE ON FUNCTION public.app_vision_ingest_token_hash() TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_vision_events_immutable ON vision_events;")
    for tbl in reversed(PHASE11_TABLES):
        op.drop_table(tbl)
    op.execute("DROP FUNCTION IF EXISTS public.app_vision_ingest_token_hash();")
