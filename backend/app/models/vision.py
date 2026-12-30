"""Phase 11 optional edge-first Smart Vision ORM models.

Strict privacy & architectural invariants:
- No facial recognition or biometric storage (enforced via DB CHECK constraint).
- Hard retention cap <= 90 days (recommended default: 0 days, in-memory frame discard).
- Append-only immutable `vision_events` telemetry ledger.
- Smart Till Check generates human-review alerts only — never automated accusation.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TenantOwnedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class CameraDevice(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Optional branch camera configuration with encrypted RTSP ref & CNDP gate."""

    __tablename__ = "camera_devices"
    __table_args__ = (
        CheckConstraint(
            "retention_days >= 0 AND retention_days <= 90",
            name="ck_camera_devices_retention_cap",
        ),
        CheckConstraint(
            "facial_recognition_disabled = TRUE",
            name="ck_camera_devices_no_facial_recognition",
        ),
        Index("ix_camera_devices_org_branch", "organization_id", "branch_id"),
        Index("ix_camera_devices_org_status", "organization_id", "status"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_label: Mapped[str] = mapped_column(String(120), nullable=False)
    camera_role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="multi_purpose",
        server_default="multi_purpose",
    )
    rtsp_url_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    rtsp_host_masked: Mapped[str | None] = mapped_column(String(160), nullable=True)
    ingest_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    ingest_token_prefix: Mapped[str | None] = mapped_column(String(16), nullable=True)
    zones: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    enabled_modules: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    privacy_mask_zones: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    retention_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    facial_recognition_disabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    cndp_review_acknowledged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    cndp_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cndp_acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cndp_declaration_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    public_signage_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="configured", server_default="configured"
    )
    edge_software_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class VisionEvent(UUIDPrimaryKeyMixin, TenantOwnedMixin, Base):
    """Append-only anonymized structured edge telemetry (zero frames, zero biometrics)."""

    __tablename__ = "vision_events"
    __table_args__ = (
        CheckConstraint(
            "people_in IS NULL OR people_in >= 0", name="ck_vision_events_people_in_non_neg"
        ),
        CheckConstraint(
            "people_out IS NULL OR people_out >= 0", name="ck_vision_events_people_out_non_neg"
        ),
        CheckConstraint(
            "occupancy_count IS NULL OR occupancy_count >= 0",
            name="ck_vision_events_occupancy_non_neg",
        ),
        CheckConstraint(
            "occupancy_capacity IS NULL OR occupancy_capacity >= 0",
            name="ck_vision_events_capacity_non_neg",
        ),
        CheckConstraint(
            "queue_length IS NULL OR queue_length >= 0", name="ck_vision_events_queue_non_neg"
        ),
        CheckConstraint(
            "avg_wait_seconds IS NULL OR avg_wait_seconds >= 0",
            name="ck_vision_events_wait_non_neg",
        ),
        CheckConstraint(
            "observed_till_interactions IS NULL OR observed_till_interactions >= 0",
            name="ck_vision_events_till_non_neg",
        ),
        CheckConstraint(
            "pos_orders_matched IS NULL OR pos_orders_matched >= 0",
            name="ck_vision_events_pos_non_neg",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_vision_events_confidence_range",
        ),
        Index("ix_vision_events_org_type_captured", "organization_id", "event_type", "captured_at"),
        Index("ix_vision_events_org_camera", "organization_id", "camera_id", "captured_at"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("camera_devices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    zone_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zone_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    people_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    people_out: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occupancy_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occupancy_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    counter_stage: Mapped[str | None] = mapped_column(String(24), nullable=True)
    queue_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_wait_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_till_interactions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pos_orders_matched: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discrepancy_delta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    edge_node_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    metadata_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class VisionAlertReview(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Human-in-the-loop review queue for Smart Till Check and operational alerts."""

    __tablename__ = "vision_alert_reviews"
    __table_args__ = (
        Index("ix_vision_reviews_org_status", "organization_id", "status"),
        Index("ix_vision_reviews_org_branch", "organization_id", "branch_id"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("camera_devices.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vision_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("vision_events.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="warning", server_default="warning"
    )
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending_human_review",
        server_default="pending_human_review",
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VisionLiveSignal(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Ephemeral WebRTC SDP/ICE signaling channel between a phone camera and owner browser."""

    __tablename__ = "vision_live_signals"
    __table_args__ = (Index("ix_vision_live_signals_cam_status", "camera_id", "status"),)

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("camera_devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    viewer_offer_sdp: Mapped[str | None] = mapped_column(Text, nullable=True)
    camera_answer_sdp: Mapped[str | None] = mapped_column(Text, nullable=True)
    viewer_ice_candidates: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    camera_ice_candidates: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="offer_ready", server_default="offer_ready"
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class VisionBridgePairing(UUIDPrimaryKeyMixin, TenantOwnedMixin, TimestampMixin, Base):
    """Zero-Docker CAFFÉA Bridge pairing (6-digit code) + ONVIF auto-discovered LAN cameras."""

    __tablename__ = "vision_bridge_pairings"

    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pairing_code: Mapped[str] = mapped_column(String(12), nullable=False, unique=True)
    bridge_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="CAFFÉA Bridge", server_default="CAFFÉA Bridge"
    )
    bridge_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    bridge_token_prefix: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    discovered_cameras: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    software_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
