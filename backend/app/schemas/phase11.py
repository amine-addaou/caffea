"""Pydantic schemas for Phase 11 optional edge-first Smart Vision."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CameraRole = Literal["entrance", "seating", "counter", "till_area", "multi_purpose"]
CameraStatus = Literal["configured", "active", "paused", "offline", "disabled"]
VisionModule = Literal[
    "people_counting",
    "occupancy_intelligence",
    "counter_eye",
    "smart_till_check",
]
VisionEventType = Literal[
    "people_count",
    "occupancy_snapshot",
    "counter_eye",
    "smart_till_check",
]
CounterStage = Literal["preparation", "ready", "pickup"]
ReviewStatus = Literal[
    "pending_human_review",
    "verified_benign",
    "pos_sync_gap",
    "escalated_audit",
    "dismissed",
]
ReviewDecisionStatus = Literal[
    "verified_benign",
    "pos_sync_gap",
    "escalated_audit",
    "dismissed",
]

PROHIBITED_BIOMETRIC_KEYWORDS: tuple[str, ...] = (
    "face",
    "facial",
    "biometric",
    "embedding",
    "identity",
    "person_name",
    "employee_id",
    "employee_name",
    "raw_frame",
    "image_base64",
    "video_blob",
)


def _check_no_prohibited_keys(data: dict[str, object]) -> dict[str, object]:
    for key in data:
        low = str(key).lower()
        for forbidden in PROHIBITED_BIOMETRIC_KEYWORDS:
            if forbidden in low:
                raise ValueError(
                    f"Prohibited biometric or raw-media metadata key '{key}' "
                    "is rejected by privacy policy."
                )
    return data


class VisionZoneDefinition(BaseModel):
    zone_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    zone_type: Literal[
        "entrance_line",
        "seating_area",
        "counter_prep",
        "counter_ready",
        "counter_pickup",
        "till_zone",
    ]
    polygon: list[list[float]] = Field(default_factory=list, max_length=16)
    capacity: int | None = Field(default=None, ge=1, le=500)


class PrivacyMaskZone(BaseModel):
    mask_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=3, max_length=160)
    polygon: list[list[float]] = Field(default_factory=list, max_length=16)


def _default_enabled_modules() -> list[VisionModule]:
    return ["people_counting"]


class CameraCreateRequest(BaseModel):
    branch_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    location_label: str = Field(min_length=2, max_length=120)
    camera_role: CameraRole = "multi_purpose"
    rtsp_url: str | None = Field(default=None, max_length=512)
    zones: list[VisionZoneDefinition] = Field(default_factory=list, max_length=24)
    enabled_modules: list[VisionModule] = Field(
        default_factory=_default_enabled_modules, max_length=4
    )
    privacy_mask_zones: list[PrivacyMaskZone] = Field(default_factory=list, max_length=16)
    retention_days: int = Field(default=0, ge=0, le=90)
    edge_software_version: str | None = Field(default=None, max_length=64)
    cndp_signage_confirmed: bool = False
    cndp_declaration_reference: str | None = Field(default=None, max_length=120)


class CameraUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    location_label: str | None = Field(default=None, min_length=2, max_length=120)
    camera_role: CameraRole | None = None
    rtsp_url: str | None = Field(default=None, max_length=512)
    zones: list[VisionZoneDefinition] | None = Field(default=None, max_length=24)
    enabled_modules: list[VisionModule] | None = Field(default=None, max_length=4)
    privacy_mask_zones: list[PrivacyMaskZone] | None = Field(default=None, max_length=16)
    retention_days: int | None = Field(default=None, ge=0, le=90)
    status: CameraStatus | None = None
    edge_software_version: str | None = Field(default=None, max_length=64)


class CameraCndpAckRequest(BaseModel):
    cndp_review_acknowledged: bool
    public_signage_confirmed: bool
    cndp_declaration_reference: str | None = Field(default=None, max_length=120)


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    name: str
    location_label: str
    camera_role: str
    rtsp_host_masked: str | None
    ingest_token_prefix: str | None
    zones: list[dict[str, object]]
    enabled_modules: list[str]
    privacy_mask_zones: list[dict[str, object]]
    retention_days: int
    facial_recognition_disabled: bool
    cndp_review_acknowledged: bool
    cndp_acknowledged_at: datetime | None
    cndp_declaration_reference: str | None
    public_signage_confirmed: bool
    status: str
    edge_software_version: str | None
    last_heartbeat_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CameraWithIngestTokenResponse(BaseModel):
    camera: CameraResponse
    edge_ingest_token: str
    security_notice: str


class EdgeVisionIngestRequest(BaseModel):
    event_type: VisionEventType
    captured_at: datetime | None = None
    zone_id: str | None = Field(default=None, max_length=64)
    zone_name: str | None = Field(default=None, max_length=120)
    people_in: int | None = Field(default=None, ge=0, le=10000)
    people_out: int | None = Field(default=None, ge=0, le=10000)
    occupancy_count: int | None = Field(default=None, ge=0, le=5000)
    occupancy_capacity: int | None = Field(default=None, ge=1, le=5000)
    counter_stage: CounterStage | None = None
    queue_length: int | None = Field(default=None, ge=0, le=500)
    avg_wait_seconds: int | None = Field(default=None, ge=0, le=86400)
    observed_till_interactions: int | None = Field(default=None, ge=0, le=500)
    window_minutes: int = Field(default=15, ge=1, le=120)
    confidence: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1"))
    model_name: str | None = Field(default="rf-detr-nano-apache2", max_length=80)
    edge_node_id: str | None = Field(default=None, max_length=80)
    metadata_json: dict[str, object] = Field(default_factory=dict)

    @field_validator("metadata_json")
    @classmethod
    def validate_no_biometrics(cls, value: dict[str, object]) -> dict[str, object]:
        return _check_no_prohibited_keys(value)


class EdgeVisionIngestAckResponse(BaseModel):
    event_id: uuid.UUID
    captured_at: datetime
    review_alert_created: bool


class EdgeHeartbeatRequest(BaseModel):
    edge_node_id: str = Field(min_length=2, max_length=80)
    edge_software_version: str = Field(default="edge-worker-1.0.0", max_length=64)
    frames_processed: int = Field(default=0, ge=0)
    pending_offline_events: int = Field(default=0, ge=0)
    zero_disk_retention_verified: bool = True


class EdgeHeartbeatAckResponse(BaseModel):
    status: Literal["ok"]
    camera_status: str
    server_time: datetime


class VisionEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    camera_id: uuid.UUID
    event_type: str
    captured_at: datetime
    zone_id: str | None
    zone_name: str | None
    people_in: int | None
    people_out: int | None
    occupancy_count: int | None
    occupancy_capacity: int | None
    counter_stage: str | None
    queue_length: int | None
    avg_wait_seconds: int | None
    observed_till_interactions: int | None
    pos_orders_matched: int | None
    discrepancy_delta: int | None
    confidence: Decimal | None
    model_name: str | None
    edge_node_id: str | None
    metadata_json: dict[str, object]
    created_at: datetime


class VisionAlertReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    camera_id: uuid.UUID
    vision_event_id: uuid.UUID
    alert_type: str
    severity: str
    summary: str
    status: str
    reviewer_notes: str | None
    reviewed_by_user_id: uuid.UUID | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class VisionReviewDecisionRequest(BaseModel):
    status: ReviewDecisionStatus
    reviewer_notes: str = Field(min_length=5, max_length=1000)

    @field_validator("reviewer_notes")
    @classmethod
    def validate_non_blank_notes(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Human review notes must contain at least 5 meaningful characters.")
        return cleaned


class VisionOverviewResponse(BaseModel):
    camera_required: bool
    module_enabled: bool
    total_cameras: int
    active_cameras: int
    cndp_acknowledged_cameras: int
    people_in_24h: int
    people_out_24h: int
    latest_occupancy_count: int | None
    latest_occupancy_capacity: int | None
    avg_counter_wait_seconds_24h: int | None
    pending_human_reviews: int
    facial_recognition_allowed: bool
    recommended_stack: dict[str, str]
    privacy_notice: str
    validation_notice: str


# ---------------------------------------------------------------------------
# WebRTC P2P Live Signaling (Phone QR Camera -> Owner Browser, zero cloud video)
# ---------------------------------------------------------------------------


class EdgeCameraConfigResponse(BaseModel):
    camera_id: uuid.UUID
    name: str
    location_label: str
    status: str
    enabled_modules: list[str]
    zones: list[dict[str, object]]
    privacy_mask_zones: list[dict[str, object]]
    cndp_ready: bool


class WebRTCOfferCreateRequest(BaseModel):
    offer_sdp: str = Field(min_length=20, max_length=32768)
    ice_candidates: list[dict[str, object]] = Field(default_factory=list, max_length=64)


class WebRTCAnswerSubmitRequest(BaseModel):
    answer_sdp: str = Field(min_length=20, max_length=32768)
    ice_candidates: list[dict[str, object]] = Field(default_factory=list, max_length=64)


class WebRTCSignalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    camera_id: uuid.UUID
    session_code: str
    viewer_offer_sdp: str | None
    camera_answer_sdp: str | None
    viewer_ice_candidates: list[dict[str, object]]
    camera_ice_candidates: list[dict[str, object]]
    status: str
    expires_at: datetime


# ---------------------------------------------------------------------------
# Zero-Docker CAFFÉA Bridge (6-Digit Pairing + ONVIF Auto-Discovery + Cloud Sync)
# ---------------------------------------------------------------------------


class BridgePairingCreateRequest(BaseModel):
    branch_id: uuid.UUID
    bridge_name: str = Field(default="PC Caisse / Boîtier Café", min_length=2, max_length=120)


class BridgePairingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    pairing_code: str
    bridge_name: str
    bridge_token_prefix: str | None
    status: str
    discovered_cameras: list[dict[str, object]]
    software_version: str | None
    last_seen_at: datetime | None
    expires_at: datetime
    created_at: datetime


class BridgeClaimPairingRequest(BaseModel):
    pairing_code: str = Field(min_length=6, max_length=12)
    software_version: str = Field(default="caffea-bridge-1.0.0", max_length=64)


class BridgeClaimPairingResponse(BaseModel):
    bridge_id: uuid.UUID
    branch_id: uuid.UUID
    bridge_name: str
    bridge_token: str
    api_base_url: str


class DiscoveredOnvifCamera(BaseModel):
    ip: str = Field(min_length=7, max_length=64)
    port: int = Field(default=554, ge=1, le=65535)
    brand: str = Field(default="ONVIF", max_length=64)
    model: str | None = Field(default=None, max_length=120)
    hardware_id: str | None = Field(default=None, max_length=120)
    suggested_rtsp_path: str = Field(default="/Streaming/Channels/101", max_length=160)


class BridgeDiscoveredReportRequest(BaseModel):
    cameras: list[DiscoveredOnvifCamera] = Field(default_factory=list, max_length=32)
    software_version: str = Field(default="caffea-bridge-1.0.0", max_length=64)


class BridgeDesiredCameraItem(BaseModel):
    camera_id: uuid.UUID
    name: str
    status: str
    rtsp_url: str | None
    enabled_modules: list[str]
    zones: list[dict[str, object]]
    privacy_mask_zones: list[dict[str, object]]


class BridgeDesiredStateResponse(BaseModel):
    bridge_id: uuid.UUID
    branch_id: uuid.UUID
    server_time: datetime
    cameras: list[BridgeDesiredCameraItem]


# ---------------------------------------------------------------------------
# Unified Live Cafe Operations Correlation (Vision + POS + Tables/QR + Shifts)
# ---------------------------------------------------------------------------


class LiveTableStatusItem(BaseModel):
    table_id: uuid.UUID
    table_number: str
    zone: str
    capacity: int
    status: str
    qr_linked: bool
    qr_label: str | None = None
    qr_public_code: str | None = None
    qr_menu_path: str | None = None
    active_order_number: str | None = None
    active_order_status: str | None = None
    active_order_source: str | None = None
    order_wait_minutes: int | None = None
    estimated_ready_minutes: int | None = None
    delivery_delayed: bool = False
    dual_verified_status: str = "libre"
    assigned_server_name: str | None = None
    assigned_server_phone: str | None = None
    replacement_server_name: str | None = None
    next_reservation_name: str | None = None
    next_reservation_at: datetime | None = None
    next_reservation_party_size: int | None = None


class LiveCounterOrderItem(BaseModel):
    order_id: uuid.UUID
    order_number: str
    table_number: str | None = None
    zone: str | None = None
    assigned_server_name: str | None = None
    assigned_server_phone: str | None = None
    source: str
    status: str
    customer_name: str | None = None
    total_amount: str
    currency: str
    wait_minutes: int
    estimated_ready_minutes: int = 8
    is_delayed: bool = False


class LiveStockConsumptionItem(BaseModel):
    item_id: uuid.UUID
    sku: str
    name: str
    category: str
    unit: str
    storage_location: str | None = None
    current_quantity: float
    min_stock_level: float
    estimated_packs_remaining: float
    estimated_consumed_today: float
    projected_hours_left: float | None = None
    stock_status: Literal["ok", "low_stock", "critical_stock"]


class LiveStaffPunctualityItem(BaseModel):
    shift_id: uuid.UUID
    employee_name: str
    employee_phone: str | None = None
    role_label: str
    assigned_zone: str | None = None
    scheduled_start: str
    scheduled_end: str
    clock_in_at: datetime | None = None
    punctuality_status: Literal["on_time", "late", "not_clocked_in", "upcoming"]
    late_minutes: int = 0


class LiveOperationalAlertItem(BaseModel):
    category: Literal[
        "table_delay", "counter_pos", "reservation", "staff", "occupancy", "stock_low"
    ]
    severity: Literal["info", "warning", "high"]
    title: str
    detail: str
    target_server_name: str | None = None
    target_server_phone: str | None = None


class VisionAiCalibrationStatus(BaseModel):
    camera_detections_today: int
    pos_orders_today: int
    camera_vs_pos_accuracy_pct: int
    drift_pct: float
    calibration_factor: float
    calibration_status: Literal["calibrated", "drift_detected", "learning_needed"]
    last_reconciled_at: datetime | None = None
    recommendation_fr: str


class LiveCameraFusionSummary(BaseModel):
    last_detection_at: datetime | None = None
    cameras_online_now: int = 0
    clients_in_room_now: int = 0
    clients_at_counter_now: int = 0
    staff_at_counter_now: int = 0
    drinks_on_counter_now: int = 0
    drinks_in_room_now: int = 0
    tables_occupied_vision_now: int = 0
    tables_waiting_service_now: int = 0
    tables_needing_cleanup_now: int = 0
    stock_containers_visible_now: int = 0
    vision_drinks_estimated_today: int = 0


class VisionLiveOperationsResponse(BaseModel):
    generated_at: datetime
    organization_slug: str
    cafe_is_open: bool = True
    cafe_hours_label: str = ""
    cafe_status_label: str = ""
    tables_total: int
    tables_available: int
    tables_occupied: int
    tables_reserved: int
    tables_with_qr: int
    delayed_orders_count: int
    active_counter_orders_count: int
    staff_on_time_count: int
    staff_late_count: int
    low_stock_count: int
    orders_served_today: int
    ai_calibration: VisionAiCalibrationStatus
    live_camera_fusion: LiveCameraFusionSummary
    tables_live: list[LiveTableStatusItem]
    counter_orders_live: list[LiveCounterOrderItem]
    stock_consumption_live: list[LiveStockConsumptionItem]
    staff_punctuality_live: list[LiveStaffPunctualityItem]
    operational_alerts: list[LiveOperationalAlertItem]


class CameraAiCalibrateRequest(BaseModel):
    masked_frame_jpeg_b64: str | None = Field(default=None, max_length=600_000)
    apply_changes: bool = True


class CameraAiCalibrateResponse(BaseModel):
    camera_id: uuid.UUID
    detected_role: CameraRole
    scene_summary_fr: str
    estimated_seat_capacity: int
    recommended_modules: list[VisionModule]
    provider_used: str
    applied: bool


class DelayAlertDispatchRequest(BaseModel):
    table_number: str | None = Field(default=None, max_length=32)
    order_number: str | None = Field(default=None, max_length=40)
    wait_minutes: int = Field(default=10, ge=0, le=600)
    server_name: str | None = Field(default=None, max_length=120)
    server_phone: str | None = Field(default=None, max_length=40)
    server_telegram_username: str | None = Field(default=None, max_length=64)
    server_telegram_chat_id: str | None = Field(default=None, max_length=32)
    custom_note: str | None = Field(default=None, max_length=300)


class DelayAlertDispatchResponse(BaseModel):
    status: Literal["dispatched"]
    alert_message_fr: str
    telegram_url: str | None = None
    telegram_api_sent: bool = False
    resolved_server_telegram: str | None = None
    whatsapp_url: str | None = None
    resolved_server_name: str | None = None
    resolved_server_phone: str | None = None
    whatsapp_api_sent: bool = False
    cafe_is_open: bool = True


HdEntityKind = Literal[
    "client_room",
    "client_counter",
    "staff_counter",
    "drink_counter",
    "drink_room",
    "table_occupied",
    "table_waiting",
    "table_cleanup",
    "table_free",
    "stock_item",
]


class VisionHdDetectionBox(BaseModel):
    """Normalized [ymin, xmin, ymax, xmax] 0..1000 spatial box (zero biometrics)."""

    box_2d: list[int] = Field(min_length=4, max_length=4)
    kind: HdEntityKind
    label_fr: str = Field(min_length=1, max_length=64)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class VisionHdStockObservation(BaseModel):
    item_label: str = Field(min_length=1, max_length=80)
    estimated_qty: int = Field(default=1, ge=0, le=5000)
    level: Literal["ok", "low", "critical"] = "ok"


class VisionHdSceneSummary(BaseModel):
    persons_total: int = Field(default=0, ge=0, le=500)
    clients_in_room: int = Field(default=0, ge=0, le=500)
    clients_at_counter: int = Field(default=0, ge=0, le=200)
    staff_at_counter: int = Field(default=0, ge=0, le=100)
    drinks_on_counter: int = Field(default=0, ge=0, le=200)
    drinks_in_room: int = Field(default=0, ge=0, le=500)
    tables_occupied_vision: int = Field(default=0, ge=0, le=200)
    tables_free_vision: int = Field(default=0, ge=0, le=200)
    tables_waiting_service: int = Field(default=0, ge=0, le=200)
    tables_needing_cleanup: int = Field(default=0, ge=0, le=200)
    stock_containers_visible: int = Field(default=0, ge=0, le=500)


class VisionHdFrameAnalyzeRequest(BaseModel):
    """Privacy-masked HD JPEG analyzed in RAM only and immediately discarded (Law 09-08)."""

    masked_frame_jpeg_b64: str = Field(min_length=100, max_length=1_200_000)
    auto_ingest: bool = True
    deep_scan: bool = False
    previous_occupancy: int | None = Field(default=None, ge=0, le=500)
    previous_drinks_on_counter: int | None = Field(default=None, ge=0, le=200)


class VisionHdFrameAnalyzeResponse(BaseModel):
    camera_id: uuid.UUID
    provider_used: str
    model_used: str
    latency_ms: int
    ingested_events: int
    operational_summary_fr: str
    scene: VisionHdSceneSummary
    detections: list[VisionHdDetectionBox]
    stock_observations: list[VisionHdStockObservation]


class CameraAiFloorplanTable(BaseModel):
    table_number: str = Field(min_length=1, max_length=32)
    zone: str = Field(default="Salle Principale", min_length=1, max_length=64)
    capacity: int = Field(default=4, ge=1, le=20)
    pos_x: int = Field(default=500, ge=0, le=1000)
    pos_y: int = Field(default=500, ge=0, le=1000)
    detected_status: Literal["available", "occupied", "needs_cleaning"] = "available"


class CameraAiFloorplanRequest(BaseModel):
    masked_frame_jpeg_b64: str = Field(min_length=100, max_length=1_400_000)
    apply_to_cafe: bool = True
    auto_create_qr: bool = True


class CameraAiFloorplanResponse(BaseModel):
    camera_id: uuid.UUID
    provider_used: str
    model_used: str
    layout_summary_fr: str
    counter_detected: bool
    counter_zone_polygon: list[list[float]]
    seating_zone_polygon: list[list[float]]
    till_zone_polygon: list[list[float]]
    detected_tables: list[CameraAiFloorplanTable]
    tables_created: int
    tables_updated: int
    qr_codes_created: int
    applied: bool
