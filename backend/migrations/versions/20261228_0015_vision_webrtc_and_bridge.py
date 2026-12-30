"""Phase 11b: WebRTC P2P signaling & Zero-Docker CAFFEA Bridge pairing tables with RLS.

Revision ID: 20261228_0015
Revises: 20261227_0014
Create Date: 2026-12-28 11:55:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261228_0015"
down_revision: str | Sequence[str] | None = "20261227_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TABLES = (
    "vision_live_signals",
    "vision_bridge_pairings",
)


def upgrade() -> None:
    # Scoped GUC helpers for Zero-Docker Bridge pairing & authenticated sync
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_vision_bridge_pairing_code()
        RETURNS TEXT
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.vision_bridge_pairing_code', true), '');
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.app_vision_bridge_token_hash()
        RETURNS TEXT
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.vision_bridge_token_hash', true), '');
        $$;
        """
    )

    # 1. vision_live_signals: ephemeral WebRTC SDP/ICE relay (zero video bytes stored)
    op.create_table(
        "vision_live_signals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "camera_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("camera_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("session_code", sa.String(32), nullable=False, unique=True),
        sa.Column("viewer_offer_sdp", sa.Text(), nullable=True),
        sa.Column("camera_answer_sdp", sa.Text(), nullable=True),
        sa.Column(
            "viewer_ice_candidates",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "camera_ice_candidates",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="offer_ready"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
    op.create_index("ix_vision_live_signals_org_id", "vision_live_signals", ["organization_id"])
    op.create_index("ix_vision_live_signals_camera_id", "vision_live_signals", ["camera_id"])
    op.create_index(
        "ix_vision_live_signals_cam_status",
        "vision_live_signals",
        ["camera_id", "status"],
    )

    # 2. vision_bridge_pairings: 6-digit pairing + ONVIF auto-discovered LAN cameras
    op.create_table(
        "vision_bridge_pairings",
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
        sa.Column("pairing_code", sa.String(12), nullable=False, unique=True),
        sa.Column("bridge_name", sa.String(120), nullable=False, server_default="CAFFÉA Bridge"),
        sa.Column("bridge_token_hash", sa.String(64), nullable=True, unique=True),
        sa.Column("bridge_token_prefix", sa.String(16), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column(
            "discovered_cameras",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("software_version", sa.String(64), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
        "ix_vision_bridge_pairings_org_id", "vision_bridge_pairings", ["organization_id"]
    )
    op.create_index("ix_vision_bridge_pairings_branch_id", "vision_bridge_pairings", ["branch_id"])
    op.create_index(
        "ix_vision_bridge_pairings_token_hash", "vision_bridge_pairings", ["bridge_token_hash"]
    )

    for tbl in NEW_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (organization_id = public.app_current_org_id())
            WITH CHECK (organization_id = public.app_current_org_id());
            """
        )

    # Scoped single-camera lookup for phone WebRTC responder (via camera edge token GUC)
    op.execute(
        """
        CREATE POLICY vision_live_signals_camera_token_access ON vision_live_signals
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM camera_devices c
                WHERE c.id = vision_live_signals.camera_id
                  AND c.ingest_token_hash IS NOT NULL
                  AND c.ingest_token_hash = public.app_vision_ingest_token_hash()
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM camera_devices c
                WHERE c.id = vision_live_signals.camera_id
                  AND c.ingest_token_hash IS NOT NULL
                  AND c.ingest_token_hash = public.app_vision_ingest_token_hash()
            )
        );
        """
    )

    # Scoped bridge lookup by 6-digit pairing code or SHA-256 bridge token hash
    op.execute(
        """
        CREATE POLICY vision_bridge_pairings_code_lookup ON vision_bridge_pairings
        FOR SELECT
        USING (
            status = 'pending'
            AND pairing_code = public.app_vision_bridge_pairing_code()
        );
        """
    )
    op.execute(
        """
        CREATE POLICY vision_bridge_pairings_token_lookup ON vision_bridge_pairings
        FOR SELECT
        USING (
            bridge_token_hash IS NOT NULL
            AND bridge_token_hash = public.app_vision_bridge_token_hash()
        );
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    vision_live_signals,
                    vision_bridge_pairings
                TO app_runtime;
                GRANT EXECUTE ON FUNCTION public.app_vision_bridge_pairing_code() TO app_runtime;
                GRANT EXECUTE ON FUNCTION public.app_vision_bridge_token_hash() TO app_runtime;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    for tbl in reversed(NEW_TABLES):
        op.drop_table(tbl)
    op.execute("DROP FUNCTION IF EXISTS public.app_vision_bridge_token_hash();")
    op.execute("DROP FUNCTION IF EXISTS public.app_vision_bridge_pairing_code();")
