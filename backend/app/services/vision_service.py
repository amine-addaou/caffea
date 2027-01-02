"""Phase 11 optional edge-first Smart Vision service.

Guarantees:
- Core SaaS never requires cameras.
- RTSP stream URLs are validated (rtsp/rtsps only), Fernet-encrypted at rest, and masked in UI.
- Facial recognition is permanently disabled (DB CHECK + schema guard).
- Cameras cannot be activated until CNDP (Morocco Law 09-08) review & public signage are confirmed.
- Single-camera scoped edge ingest tokens cannot read tenant orders, staff, or other cameras.
- Smart Till Check generates strictly neutral human-review alerts (zero automated accusation).
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import secrets
import time
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, cast
from urllib.parse import quote, urlparse

import httpx
from fastapi import status
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.database.session import apply_rls_tenant_scope, db_session, tenant_scoped_session
from app.integrations.telegram_dispatch import (
    build_telegram_url,
    is_bot_push_configured,
    normalize_telegram_username,
    parse_chat_id,
    resolve_owner_telegram_chat_ids,
    send_telegram_text,
)
from app.models.employees import EmployeeProfile
from app.models.inventory import InventoryItem
from app.models.operations import CafeTable, Order, OrderItem, QRCode, Reservation
from app.models.tenant import Branch, Organization
from app.models.vision import (
    CameraDevice,
    VisionAlertReview,
    VisionBridgePairing,
    VisionEvent,
    VisionLiveSignal,
)
from app.models.workforce_equipment import AttendanceRecord, WorkforceShift
from app.schemas.phase11 import (
    BridgeClaimPairingRequest,
    BridgeClaimPairingResponse,
    BridgeDesiredCameraItem,
    BridgeDesiredStateResponse,
    BridgeDiscoveredReportRequest,
    BridgePairingCreateRequest,
    BridgePairingResponse,
    CameraAiCalibrateRequest,
    CameraAiCalibrateResponse,
    CameraAiFloorplanRequest,
    CameraAiFloorplanResponse,
    CameraAiFloorplanTable,
    CameraCndpAckRequest,
    CameraCreateRequest,
    CameraResponse,
    CameraRole,
    CameraUpdateRequest,
    CameraWithIngestTokenResponse,
    DelayAlertDispatchRequest,
    DelayAlertDispatchResponse,
    EdgeCameraConfigResponse,
    EdgeHeartbeatAckResponse,
    EdgeHeartbeatRequest,
    EdgeVisionIngestAckResponse,
    EdgeVisionIngestRequest,
    HdEntityKind,
    LiveCameraFusionSummary,
    LiveCounterOrderItem,
    LiveOperationalAlertItem,
    LiveStaffPunctualityItem,
    LiveStockConsumptionItem,
    LiveTableStatusItem,
    VisionAiCalibrationStatus,
    VisionAlertReviewResponse,
    VisionEventResponse,
    VisionHdDetectionBox,
    VisionHdFrameAnalyzeRequest,
    VisionHdFrameAnalyzeResponse,
    VisionHdSceneSummary,
    VisionHdStockObservation,
    VisionLiveOperationsResponse,
    VisionModule,
    VisionOverviewResponse,
    VisionReviewDecisionRequest,
    WebRTCAnswerSubmitRequest,
    WebRTCOfferCreateRequest,
    WebRTCSignalResponse,
)
from app.security.encryption import decrypt_secret, encrypt_secret
from app.security.tokens import generate_opaque_token, hash_token
from app.services.audit_service import record_audit_event
from app.services.automation_service import create_notification_row
from app.services.billing_service import enforce_camera_entitlement
from app.services.cafe_hours import DAY_KEYS, get_cafe_hours_status

EVENT_TO_MODULE_MAP: dict[str, str] = {
    "people_count": "people_counting",
    "occupancy_snapshot": "occupancy_intelligence",
    "counter_eye": "counter_eye",
    "smart_till_check": "smart_till_check",
}

logger = logging.getLogger(__name__)

RECOMMENDED_APACHE_STACK: dict[str, str] = {
    "video_io": "OpenCV (Apache-2.0)",
    "object_detection": "RF-DETR / RT-DETR (Apache-2.0)",
    "multi_object_tracking": "ByteTrack (MIT)",
    "dataset_annotation": "CVAT (MIT)",
    "video_retention_default": "0 days (in-memory frame discard on café edge node)",
}

CNDP_PRIVACY_NOTICE = (
    "Facial recognition and biometric profiling are strictly prohibited and disabled at the "
    "database level. Prior Morocco Law 09-08 / CNDP review, declaration/authorization where "
    "applicable, and visible on-site customer signage are required before live camera operation."
)

REAL_WORLD_VALIDATION_NOTICE = (
    "Computer-vision telemetry is an operational estimate subject to lighting, camera angle, and "
    "occlusion. Real-world café footage evaluation is required before treating any vision metric "
    "as production-grade. Smart Till Check flags require human verification only."
)


def _assert_branch_access(principal: AuthPrincipal, branch_id: uuid.UUID) -> None:
    if not principal.all_branches and branch_id not in principal.allowed_branch_ids:
        raise ForbiddenError("You are not authorized to access this branch.")


def _is_local_lan_host(hostname: str) -> bool:
    host = hostname.strip().lower()
    if host in {"localhost", "mediamtx"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def _validate_and_encrypt_rtsp(raw_url: str | None) -> tuple[str | None, str | None]:
    """Validate local RTSP/RTSPS or private-LAN HTTP(S) camera URL, encrypt, and mask."""
    if raw_url is None:
        return None, None
    cleaned = raw_url.strip()
    if not cleaned:
        return None, None
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    hostname = parsed.hostname or ""
    valid_rtsp = scheme in {"rtsp", "rtsps"} and bool(hostname)
    valid_local_http = (
        scheme in {"http", "https"} and bool(hostname) and _is_local_lan_host(hostname)
    )
    if not (valid_rtsp or valid_local_http):
        raise AppError(
            code="invalid_rtsp_url",
            title="Invalid Camera Stream URL",
            detail=(
                "Only local rtsp://, rtsps://, or private-LAN http(s):// camera stream URLs "
                "(e.g. 192.168.x.x) are allowed."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    port_suffix = f":{parsed.port}" if parsed.port else ""
    auth_prefix = "***@" if parsed.username or parsed.password else ""
    masked = f"{scheme}://{auth_prefix}{hostname}{port_suffix}/***"
    settings = get_settings()
    encrypted = encrypt_secret(cleaned, master_secret=settings.secret_key.get_secret_value())
    return encrypted, masked


def _issue_edge_token() -> tuple[str, str, str]:
    raw_token = f"vis_{generate_opaque_token(32)}"
    return raw_token, hash_token(raw_token), raw_token[:12]


async def _get_camera_or_404(
    db: AsyncSession, camera_id: uuid.UUID, principal: AuthPrincipal
) -> CameraDevice:
    camera = (
        await db.execute(select(CameraDevice).where(CameraDevice.id == camera_id))
    ).scalar_one_or_none()
    if camera is None:
        raise AppError(
            code="camera_not_found",
            title="Camera Not Found",
            detail="The requested camera device was not found in this organization.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    _assert_branch_access(principal, camera.branch_id)
    return camera


async def get_vision_overview(
    principal: AuthPrincipal,
    *,
    branch_id: uuid.UUID | None = None,
    since: datetime | None = None,
) -> VisionOverviewResponse:
    assert principal.organization_id is not None
    if branch_id is not None:
        _assert_branch_access(principal, branch_id)

    cutoff_24h = datetime.now(UTC) - timedelta(hours=24)
    if since is not None:
        since_utc = since if since.tzinfo is not None else since.replace(tzinfo=UTC)
        cutoff_24h = max(cutoff_24h, since_utc)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        enabled_modules = org.enabled_modules if isinstance(org.enabled_modules, dict) else {}
        module_enabled = bool(enabled_modules.get("smart_vision", False))

        cam_stmt = select(CameraDevice).where(CameraDevice.status != "disabled")
        if branch_id is not None:
            cam_stmt = cam_stmt.where(CameraDevice.branch_id == branch_id)
        elif not principal.all_branches:
            cam_stmt = cam_stmt.where(CameraDevice.branch_id.in_(principal.allowed_branch_ids))
        cameras = list((await db.execute(cam_stmt)).scalars().all())
        visible_camera_ids = [c.id for c in cameras]

        total_cameras = len(cameras)
        active_cameras = sum(1 for c in cameras if c.status == "active")
        cndp_acked = sum(
            1 for c in cameras if c.cndp_review_acknowledged and c.public_signage_confirmed
        )

        # 24h People Counting aggregate (excluding deleted/disabled cameras)
        if not visible_camera_ids:
            people_in_24h = 0
            people_out_24h = 0
            latest_occ = None
            avg_wait = None
            pending_reviews = 0
        else:
            pc_stmt = select(
                func.coalesce(func.sum(VisionEvent.people_in), 0),
                func.coalesce(func.sum(VisionEvent.people_out), 0),
            ).where(
                VisionEvent.event_type == "people_count",
                VisionEvent.captured_at >= cutoff_24h,
                VisionEvent.camera_id.in_(visible_camera_ids),
            )
            pc_row = (await db.execute(pc_stmt)).one()
            people_in_24h = int(pc_row[0] or 0)
            people_out_24h = int(pc_row[1] or 0)

            occ_stmt = (
                select(VisionEvent)
                .where(
                    VisionEvent.event_type == "occupancy_snapshot",
                    VisionEvent.captured_at >= cutoff_24h,
                    VisionEvent.camera_id.in_(visible_camera_ids),
                )
                .order_by(VisionEvent.captured_at.desc())
                .limit(1)
            )
            latest_occ = (await db.execute(occ_stmt)).scalar_one_or_none()

            ce_stmt = select(func.avg(VisionEvent.avg_wait_seconds)).where(
                VisionEvent.event_type == "counter_eye",
                VisionEvent.captured_at >= cutoff_24h,
                VisionEvent.avg_wait_seconds.is_not(None),
                VisionEvent.camera_id.in_(visible_camera_ids),
            )
            avg_wait_raw = (await db.execute(ce_stmt)).scalar_one_or_none()
            avg_wait = round(float(avg_wait_raw)) if avg_wait_raw is not None else None

            rev_stmt = select(func.count(VisionAlertReview.id)).where(
                VisionAlertReview.status == "pending_human_review",
                VisionAlertReview.camera_id.in_(visible_camera_ids),
            )
            pending_reviews = int((await db.execute(rev_stmt)).scalar_one() or 0)

        return VisionOverviewResponse(
            camera_required=False,
            module_enabled=module_enabled or active_cameras > 0,
            total_cameras=total_cameras,
            active_cameras=active_cameras,
            cndp_acknowledged_cameras=cndp_acked,
            people_in_24h=people_in_24h,
            people_out_24h=people_out_24h,
            latest_occupancy_count=latest_occ.occupancy_count if latest_occ else None,
            latest_occupancy_capacity=latest_occ.occupancy_capacity if latest_occ else None,
            avg_counter_wait_seconds_24h=avg_wait,
            pending_human_reviews=pending_reviews,
            facial_recognition_allowed=False,
            recommended_stack=dict(RECOMMENDED_APACHE_STACK),
            privacy_notice=CNDP_PRIVACY_NOTICE,
            validation_notice=REAL_WORLD_VALIDATION_NOTICE,
        )


async def list_cameras(principal: AuthPrincipal) -> list[CameraResponse]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = (
            select(CameraDevice)
            .where(CameraDevice.status != "disabled")
            .order_by(CameraDevice.created_at.desc())
        )
        if not principal.all_branches:
            stmt = stmt.where(CameraDevice.branch_id.in_(principal.allowed_branch_ids))
        rows = list((await db.execute(stmt)).scalars().all())
        return [CameraResponse.model_validate(row) for row in rows]


async def create_camera(
    payload: CameraCreateRequest, *, principal: AuthPrincipal
) -> CameraWithIngestTokenResponse:
    assert principal.organization_id is not None
    _assert_branch_access(principal, payload.branch_id)
    rtsp_encrypted, rtsp_masked = _validate_and_encrypt_rtsp(payload.rtsp_url)
    raw_token, token_digest, token_prefix = _issue_edge_token()

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        await enforce_camera_entitlement(db, principal.organization_id)
        branch = (
            await db.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise AppError(
                code="branch_not_found",
                title="Branch Not Found",
                detail="The specified branch does not exist in your organization.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        deduped_modules = list(dict.fromkeys(payload.enabled_modules))
        now = datetime.now(UTC)
        cndp_ok = bool(payload.cndp_signage_confirmed)
        cndp_ref = (
            payload.cndp_declaration_reference.strip()
            if payload.cndp_declaration_reference
            else None
        )
        camera = CameraDevice(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            name=payload.name.strip(),
            location_label=payload.location_label.strip(),
            camera_role=payload.camera_role,
            rtsp_url_encrypted=rtsp_encrypted,
            rtsp_host_masked=rtsp_masked,
            ingest_token_hash=token_digest,
            ingest_token_prefix=token_prefix,
            zones=[z.model_dump() for z in payload.zones],
            enabled_modules=deduped_modules,
            privacy_mask_zones=[m.model_dump() for m in payload.privacy_mask_zones],
            retention_days=payload.retention_days,
            facial_recognition_disabled=True,
            cndp_review_acknowledged=cndp_ok,
            cndp_acknowledged_at=now if cndp_ok else None,
            cndp_acknowledged_by_user_id=principal.user_id if cndp_ok else None,
            cndp_declaration_reference=cndp_ref,
            public_signage_confirmed=cndp_ok,
            status="active" if cndp_ok else "configured",
            edge_software_version=payload.edge_software_version,
        )
        db.add(camera)
        await db.flush()

        await record_audit_event(
            db,
            action="vision.camera_registered",
            resource_type="camera_device",
            resource_id=str(camera.id),
            organization_id=principal.organization_id,
            branch_id=camera.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={
                "camera_name": camera.name,
                "camera_role": camera.camera_role,
                "enabled_modules": deduped_modules,
                "retention_days": camera.retention_days,
                "rtsp_host_masked": rtsp_masked,
            },
        )
        return CameraWithIngestTokenResponse(
            camera=CameraResponse.model_validate(camera),
            edge_ingest_token=raw_token,
            security_notice=(
                "Store this single-camera edge token securely on your café edge node. "
                "It will not be displayed again; rotate it if compromised."
            ),
        )


async def acknowledge_camera_cndp(
    camera_id: uuid.UUID,
    payload: CameraCndpAckRequest,
    *,
    principal: AuthPrincipal,
) -> CameraResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        camera.cndp_review_acknowledged = payload.cndp_review_acknowledged
        camera.public_signage_confirmed = payload.public_signage_confirmed
        camera.cndp_declaration_reference = (
            payload.cndp_declaration_reference.strip()
            if payload.cndp_declaration_reference
            else None
        )
        if payload.cndp_review_acknowledged and payload.public_signage_confirmed:
            camera.cndp_acknowledged_at = datetime.now(UTC)
            camera.cndp_acknowledged_by_user_id = principal.user_id
        else:
            camera.cndp_acknowledged_at = None
            camera.cndp_acknowledged_by_user_id = None
            if camera.status == "active":
                camera.status = "paused"
        await db.flush()

        await record_audit_event(
            db,
            action="vision.cndp_compliance_updated",
            resource_type="camera_device",
            resource_id=str(camera.id),
            organization_id=principal.organization_id,
            branch_id=camera.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={
                "cndp_review_acknowledged": camera.cndp_review_acknowledged,
                "public_signage_confirmed": camera.public_signage_confirmed,
                "cndp_declaration_reference": camera.cndp_declaration_reference,
                "status": camera.status,
            },
        )
        return CameraResponse.model_validate(camera)


async def delete_camera(
    camera_id: uuid.UUID, *, principal: AuthPrincipal
) -> dict[str, str]:
    """Remove a camera cleanly: revoke edge token, hard-delete if unused, else soft-disable."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        cam_name = camera.name
        branch_id = camera.branch_id

        events_count = int(
            (
                await db.execute(
                    select(func.count(VisionEvent.id)).where(VisionEvent.camera_id == camera.id)
                )
            ).scalar_one()
        )
        reviews_count = int(
            (
                await db.execute(
                    select(func.count(VisionAlertReview.id)).where(
                        VisionAlertReview.camera_id == camera.id
                    )
                )
            ).scalar_one()
        )

        # Immediately close any live WebRTC signals for this camera
        await db.execute(
            delete(VisionLiveSignal).where(VisionLiveSignal.camera_id == camera.id)
        )

        if events_count == 0 and reviews_count == 0:
            await db.delete(camera)
            mode = "deleted"
        else:
            # Wipe IP/credentials, revoke token, hide camera & its old metrics from UI
            _, revoked_hash, revoked_prefix = _issue_edge_token()
            camera.status = "disabled"
            camera.rtsp_url_encrypted = None
            camera.rtsp_host_masked = None
            camera.ingest_token_hash = revoked_hash
            camera.ingest_token_prefix = revoked_prefix
            camera.last_heartbeat_at = None
            mode = "archived"

        await record_audit_event(
            db,
            action="vision.camera_removed",
            resource_type="camera_device",
            organization_id=principal.organization_id,
            branch_id=branch_id,
            actor_user_id=principal.user_id,
            resource_id=str(camera_id),
            details={"name": cam_name, "mode": mode},
        )
        return {"status": mode, "camera_id": str(camera_id)}


async def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> CameraResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)

        if payload.status == "active" and not (
            camera.cndp_review_acknowledged and camera.public_signage_confirmed
        ):
            raise AppError(
                code="vision_cndp_gate_required",
                title="CNDP & Public Signage Gate Required",
                detail=(
                    "A camera cannot be activated until Morocco Law 09-08 / CNDP legal review "
                    "acknowledgment and visible public signage confirmation are recorded."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        if payload.name is not None:
            camera.name = payload.name.strip()
        if payload.location_label is not None:
            camera.location_label = payload.location_label.strip()
        if payload.camera_role is not None:
            camera.camera_role = payload.camera_role
        if payload.rtsp_url is not None:
            enc, masked = _validate_and_encrypt_rtsp(payload.rtsp_url)
            camera.rtsp_url_encrypted = enc
            camera.rtsp_host_masked = masked
        if payload.zones is not None:
            camera.zones = [z.model_dump() for z in payload.zones]
        if payload.enabled_modules is not None:
            camera.enabled_modules = list(dict.fromkeys(payload.enabled_modules))
        if payload.privacy_mask_zones is not None:
            camera.privacy_mask_zones = [m.model_dump() for m in payload.privacy_mask_zones]
        if payload.retention_days is not None:
            camera.retention_days = payload.retention_days
        if payload.edge_software_version is not None:
            camera.edge_software_version = payload.edge_software_version
        if payload.status is not None:
            camera.status = payload.status
        await db.flush()

        await record_audit_event(
            db,
            action="vision.camera_updated",
            resource_type="camera_device",
            resource_id=str(camera.id),
            organization_id=principal.organization_id,
            branch_id=camera.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"status": camera.status, "enabled_modules": camera.enabled_modules},
        )
        return CameraResponse.model_validate(camera)


async def rotate_camera_ingest_token(
    camera_id: uuid.UUID, *, principal: AuthPrincipal
) -> CameraWithIngestTokenResponse:
    assert principal.organization_id is not None
    raw_token, token_digest, token_prefix = _issue_edge_token()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        camera.ingest_token_hash = token_digest
        camera.ingest_token_prefix = token_prefix
        await db.flush()

        await record_audit_event(
            db,
            action="vision.edge_token_rotated",
            resource_type="camera_device",
            resource_id=str(camera.id),
            organization_id=principal.organization_id,
            branch_id=camera.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={"ingest_token_prefix": token_prefix},
        )
        return CameraWithIngestTokenResponse(
            camera=CameraResponse.model_validate(camera),
            edge_ingest_token=raw_token,
            security_notice=(
                "Previous edge token has been revoked immediately. Update your café edge worker "
                "with this replacement token."
            ),
        )


async def _record_vision_event_for_camera(
    db: AsyncSession,
    camera: CameraDevice,
    payload: EdgeVisionIngestRequest,
    *,
    now: datetime,
    captured_at: datetime,
    software_version: str | None = None,
) -> EdgeVisionIngestAckResponse:
    """Validate Law 09-08 gates, persist anonymized vision event, and emit human-review alerts."""
    if camera.status != "active":
        raise ForbiddenError(
            f"Camera '{camera.name}' is currently '{camera.status}' and "
            "not accepting telemetry."
        )
    if not (camera.cndp_review_acknowledged and camera.public_signage_confirmed):
        raise ForbiddenError(
            "Camera lacks confirmed Law 09-08 / CNDP review and signage attestation."
        )

    required_module = EVENT_TO_MODULE_MAP[payload.event_type]
    if required_module not in camera.enabled_modules:
        raise ForbiddenError(
            f"Vision module '{required_module}' is not enabled on camera '{camera.name}'."
        )

    camera.last_heartbeat_at = now
    if software_version:
        camera.edge_software_version = software_version[:64]

    pos_orders_matched: int | None = None
    discrepancy_delta: int | None = None
    review_alert: VisionAlertReview | None = None

    if payload.event_type == "smart_till_check":
        observed = payload.observed_till_interactions or 0
        window_start = captured_at - timedelta(minutes=payload.window_minutes)
        pos_count_stmt = select(func.count(Order.id)).where(
            Order.branch_id == camera.branch_id,
            Order.created_at >= window_start,
            Order.created_at <= captured_at + timedelta(minutes=1),
            Order.status != "cancelled",
        )
        pos_orders_matched = int((await db.execute(pos_count_stmt)).scalar_one() or 0)
        discrepancy_delta = observed - pos_orders_matched

    event = VisionEvent(
        organization_id=camera.organization_id,
        branch_id=camera.branch_id,
        camera_id=camera.id,
        event_type=payload.event_type,
        captured_at=captured_at,
        zone_id=payload.zone_id,
        zone_name=payload.zone_name,
        people_in=payload.people_in,
        people_out=payload.people_out,
        occupancy_count=payload.occupancy_count,
        occupancy_capacity=payload.occupancy_capacity,
        counter_stage=payload.counter_stage,
        queue_length=payload.queue_length,
        avg_wait_seconds=payload.avg_wait_seconds,
        observed_till_interactions=payload.observed_till_interactions,
        pos_orders_matched=pos_orders_matched,
        discrepancy_delta=discrepancy_delta,
        confidence=payload.confidence,
        model_name=payload.model_name,
        edge_node_id=payload.edge_node_id,
        metadata_json=dict(payload.metadata_json),
    )
    db.add(event)
    await db.flush()

    # Neutral, strictly human-review alert generation (NEVER accuses employees)
    if (
        payload.event_type == "smart_till_check"
        and discrepancy_delta is not None
        and discrepancy_delta >= 2
    ):
        review_alert = VisionAlertReview(
            organization_id=camera.organization_id,
            branch_id=camera.branch_id,
            camera_id=camera.id,
            vision_event_id=event.id,
            alert_type="smart_till_discrepancy",
            severity="high" if discrepancy_delta >= 4 else "warning",
            summary=(
                f"Smart Till Check observed {payload.observed_till_interactions} counter "
                f"interactions vs {pos_orders_matched} recorded POS orders in a "
                f"{payload.window_minutes}-minute window (delta +{discrepancy_delta}). "
                "Human POS reconciliation required; visual detection cannot confirm misconduct."
            ),
            status="pending_human_review",
        )
    elif (
        payload.event_type == "counter_eye"
        and payload.avg_wait_seconds is not None
        and payload.avg_wait_seconds >= 420
    ):
        review_alert = VisionAlertReview(
            organization_id=camera.organization_id,
            branch_id=camera.branch_id,
            camera_id=camera.id,
            vision_event_id=event.id,
            alert_type="counter_bottleneck",
            severity="warning",
            summary=(
                f"Counter Eye ({payload.counter_stage or 'counter'}) estimated average wait "
                f"of {payload.avg_wait_seconds}s with queue length {payload.queue_length or 0}."
            ),
            status="pending_human_review",
        )
    elif (
        payload.event_type == "occupancy_snapshot"
        and payload.occupancy_count is not None
        and payload.occupancy_capacity
        and payload.occupancy_count / payload.occupancy_capacity >= 0.95
    ):
        review_alert = VisionAlertReview(
            organization_id=camera.organization_id,
            branch_id=camera.branch_id,
            camera_id=camera.id,
            vision_event_id=event.id,
            alert_type="occupancy_high",
            severity="info",
            summary=(
                f"Zone '{payload.zone_name or payload.zone_id or 'seating'}' reached "
                f"{payload.occupancy_count}/{payload.occupancy_capacity} estimated occupancy."
            ),
            status="pending_human_review",
        )

    if review_alert is not None:
        db.add(review_alert)
        await db.flush()
        from app.services.automation_service import emit_business_event

        await emit_business_event(
            db,
            organization_id=camera.organization_id,
            trigger_type="unusual_activity",
            idempotency_key=f"vision_alert:{review_alert.id.hex[:16]}",
            trigger_payload={
                "camera_id": str(camera.id),
                "alert_type": review_alert.alert_type,
                "severity": review_alert.severity,
                "summary": review_alert.summary,
            },
            branch_id=camera.branch_id,
        )

    return EdgeVisionIngestAckResponse(
        event_id=event.id,
        captured_at=event.captured_at,
        review_alert_created=review_alert is not None,
    )


async def ingest_browser_live_event(
    camera_id: uuid.UUID,
    payload: EdgeVisionIngestRequest,
    *,
    principal: AuthPrincipal,
) -> EdgeVisionIngestAckResponse:
    """Zero-installation browser live AI ingestion using the owner's authenticated session."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    captured_at = payload.captured_at or now
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        return await _record_vision_event_for_camera(
            db,
            camera,
            payload,
            now=now,
            captured_at=captured_at,
            software_version="browser-ai-1.0",
        )


async def ingest_edge_event(
    payload: EdgeVisionIngestRequest, *, raw_edge_token: str | None
) -> EdgeVisionIngestAckResponse:
    """Authenticate single-camera edge token via RLS GUC and store anonymized telemetry."""
    if not raw_edge_token or not raw_edge_token.strip():
        raise UnauthorizedError("Missing X-Vision-Edge-Token header.")

    token_digest = hash_token(raw_edge_token.strip())
    now = datetime.now(UTC)
    captured_at = payload.captured_at or now
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=UTC)

    async with db_session() as db:
        # 1. Scoped single-camera lookup using dedicated RLS GUC (zero org access yet)
        await db.execute(
            text("SELECT set_config('app.vision_ingest_token_hash', :digest, true)"),
            {"digest": token_digest},
        )
        camera = (
            await db.execute(
                select(CameraDevice).where(CameraDevice.ingest_token_hash == token_digest)
            )
        ).scalar_one_or_none()
        if camera is None:
            raise UnauthorizedError("Invalid or revoked edge ingest token.")

        # 2. Switch into camera's own organization RLS context server-side to record event
        await apply_rls_tenant_scope(db, camera.organization_id)
        return await _record_vision_event_for_camera(
            db,
            camera,
            payload,
            now=now,
            captured_at=captured_at,
        )


async def record_edge_heartbeat(
    payload: EdgeHeartbeatRequest, *, raw_edge_token: str | None
) -> EdgeHeartbeatAckResponse:
    """Authenticate single-camera edge token and record 24/7 liveness heartbeat."""
    if not raw_edge_token or not raw_edge_token.strip():
        raise UnauthorizedError("Missing X-Vision-Edge-Token header.")

    token_digest = hash_token(raw_edge_token.strip())
    now = datetime.now(UTC)

    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.vision_ingest_token_hash', :digest, true)"),
            {"digest": token_digest},
        )
        camera = (
            await db.execute(
                select(CameraDevice).where(CameraDevice.ingest_token_hash == token_digest)
            )
        ).scalar_one_or_none()
        if camera is None:
            raise UnauthorizedError("Invalid or revoked edge ingest token.")

        if camera.status in ("disabled", "paused"):
            raise ForbiddenError(
                f"Camera '{camera.name}' is '{camera.status}' and not accepting heartbeats."
            )

        await apply_rls_tenant_scope(db, camera.organization_id)
        camera.last_heartbeat_at = now
        camera.edge_software_version = payload.edge_software_version[:64]
        if (
            camera.status == "offline"
            and camera.cndp_review_acknowledged
            and camera.public_signage_confirmed
        ):
            camera.status = "active"
        await db.flush()
        return EdgeHeartbeatAckResponse(
            status="ok",
            camera_status=camera.status,
            server_time=now,
        )


async def list_vision_events(
    principal: AuthPrincipal,
    *,
    event_type: str | None = None,
    camera_id: uuid.UUID | None = None,
    since: datetime | None = None,
    limit: int = 50,
) -> list[VisionEventResponse]:
    assert principal.organization_id is not None
    bounded_limit = max(1, min(limit, 200))
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        active_cam_ids_stmt = select(CameraDevice.id).where(CameraDevice.status != "disabled")
        stmt = (
            select(VisionEvent)
            .where(VisionEvent.camera_id.in_(active_cam_ids_stmt))
            .order_by(VisionEvent.captured_at.desc())
            .limit(bounded_limit)
        )
        if not principal.all_branches:
            stmt = stmt.where(VisionEvent.branch_id.in_(principal.allowed_branch_ids))
        if event_type:
            stmt = stmt.where(VisionEvent.event_type == event_type)
        if camera_id:
            stmt = stmt.where(VisionEvent.camera_id == camera_id)
        if since is not None:
            since_utc = since if since.tzinfo is not None else since.replace(tzinfo=UTC)
            stmt = stmt.where(VisionEvent.captured_at >= since_utc)
        rows = list((await db.execute(stmt)).scalars().all())
        return [VisionEventResponse.model_validate(row) for row in rows]


async def list_vision_reviews(
    principal: AuthPrincipal, *, status_filter: str | None = None
) -> list[VisionAlertReviewResponse]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        active_cam_ids_stmt = select(CameraDevice.id).where(CameraDevice.status != "disabled")
        stmt = (
            select(VisionAlertReview)
            .where(VisionAlertReview.camera_id.in_(active_cam_ids_stmt))
            .order_by(VisionAlertReview.created_at.desc())
            .limit(100)
        )
        if not principal.all_branches:
            stmt = stmt.where(VisionAlertReview.branch_id.in_(principal.allowed_branch_ids))
        if status_filter:
            stmt = stmt.where(VisionAlertReview.status == status_filter)
        rows = list((await db.execute(stmt)).scalars().all())
        return [VisionAlertReviewResponse.model_validate(row) for row in rows]


async def decide_vision_review(
    review_id: uuid.UUID,
    payload: VisionReviewDecisionRequest,
    *,
    principal: AuthPrincipal,
) -> VisionAlertReviewResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        review = (
            await db.execute(select(VisionAlertReview).where(VisionAlertReview.id == review_id))
        ).scalar_one_or_none()
        if review is None:
            raise AppError(
                code="vision_review_not_found",
                title="Vision Review Not Found",
                detail="The requested human-review alert was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        _assert_branch_access(principal, review.branch_id)

        review.status = payload.status
        review.reviewer_notes = payload.reviewer_notes
        review.reviewed_by_user_id = principal.user_id
        review.reviewed_at = datetime.now(UTC)
        await db.flush()

        await record_audit_event(
            db,
            action="vision.alert_reviewed",
            resource_type="vision_alert_review",
            resource_id=str(review.id),
            organization_id=principal.organization_id,
            branch_id=review.branch_id,
            actor_user_id=principal.user_id,
            ip_address=principal.ip_address,
            user_agent=principal.user_agent,
            details={
                "alert_type": review.alert_type,
                "decision_status": review.status,
                "vision_event_id": str(review.vision_event_id),
            },
        )
        return VisionAlertReviewResponse.model_validate(review)


# ---------------------------------------------------------------------------
# Solution 1: Phone QR Web Camera Config & WebRTC P2P Signaling (0 cloud video)
# ---------------------------------------------------------------------------


async def _lookup_camera_by_edge_token(
    db: AsyncSession, raw_edge_token: str | None
) -> CameraDevice:
    if not raw_edge_token or not raw_edge_token.strip():
        raise UnauthorizedError("Missing X-Vision-Edge-Token header.")
    token_digest = hash_token(raw_edge_token.strip())
    await db.execute(
        text("SELECT set_config('app.vision_ingest_token_hash', :digest, true)"),
        {"digest": token_digest},
    )
    camera = (
        await db.execute(
            select(CameraDevice).where(CameraDevice.ingest_token_hash == token_digest)
        )
    ).scalar_one_or_none()
    if camera is None or camera.status == "disabled":
        raise UnauthorizedError("Invalid or revoked camera QR/edge token.")
    return camera


async def get_edge_camera_config(
    *, raw_edge_token: str | None
) -> EdgeCameraConfigResponse:
    """Return single-camera config for a scanned phone/tablet web camera node."""
    async with db_session() as db:
        camera = await _lookup_camera_by_edge_token(db, raw_edge_token)
        return EdgeCameraConfigResponse(
            camera_id=camera.id,
            name=camera.name,
            location_label=camera.location_label,
            status=camera.status,
            enabled_modules=list(camera.enabled_modules),
            zones=list(camera.zones),
            privacy_mask_zones=list(camera.privacy_mask_zones),
            cndp_ready=bool(
                camera.cndp_review_acknowledged and camera.public_signage_confirmed
            ),
        )


async def create_webrtc_offer(
    camera_id: uuid.UUID,
    payload: WebRTCOfferCreateRequest,
    *,
    principal: AuthPrincipal,
) -> WebRTCSignalResponse:
    """Owner browser posts an encrypted WebRTC offer to view a remote phone camera live."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    session_code = f"rtc_{generate_opaque_token(16)}"
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        # Clean stale sessions for this camera
        await db.execute(
            delete(VisionLiveSignal).where(VisionLiveSignal.camera_id == camera.id)
        )
        sig = VisionLiveSignal(
            organization_id=principal.organization_id,
            camera_id=camera.id,
            session_code=session_code,
            viewer_offer_sdp=payload.offer_sdp,
            viewer_ice_candidates=list(payload.ice_candidates),
            camera_ice_candidates=[],
            status="offer_ready",
            expires_at=now + timedelta(minutes=5),
        )
        db.add(sig)
        await db.flush()
        return WebRTCSignalResponse.model_validate(sig)


async def get_webrtc_signal_status(
    camera_id: uuid.UUID,
    session_code: str,
    *,
    principal: AuthPrincipal,
) -> WebRTCSignalResponse:
    """Owner browser polls for the phone camera's WebRTC SDP answer."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        await _get_camera_or_404(db, camera_id, principal)
        sig = (
            await db.execute(
                select(VisionLiveSignal).where(
                    VisionLiveSignal.camera_id == camera_id,
                    VisionLiveSignal.session_code == session_code,
                )
            )
        ).scalar_one_or_none()
        if sig is None:
            raise AppError(
                code="webrtc_signal_not_found",
                title="Live Session Not Found",
                detail="This live viewing session has expired or been closed.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return WebRTCSignalResponse.model_validate(sig)


async def poll_pending_webrtc_offer(
    *, raw_edge_token: str | None
) -> WebRTCSignalResponse | None:
    """Phone camera polls for an incoming live-view offer from the café owner."""
    now = datetime.now(UTC)
    async with db_session() as db:
        camera = await _lookup_camera_by_edge_token(db, raw_edge_token)
        await apply_rls_tenant_scope(db, camera.organization_id)
        sig = (
            await db.execute(
                select(VisionLiveSignal)
                .where(
                    VisionLiveSignal.camera_id == camera.id,
                    VisionLiveSignal.status == "offer_ready",
                    VisionLiveSignal.expires_at > now,
                )
                .order_by(VisionLiveSignal.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if sig is None:
            return None
        return WebRTCSignalResponse.model_validate(sig)


async def submit_webrtc_answer(
    session_code: str,
    payload: WebRTCAnswerSubmitRequest,
    *,
    raw_edge_token: str | None,
) -> WebRTCSignalResponse:
    """Phone camera submits its WebRTC SDP answer so P2P video starts directly."""
    async with db_session() as db:
        camera = await _lookup_camera_by_edge_token(db, raw_edge_token)
        await apply_rls_tenant_scope(db, camera.organization_id)
        sig = (
            await db.execute(
                select(VisionLiveSignal).where(
                    VisionLiveSignal.camera_id == camera.id,
                    VisionLiveSignal.session_code == session_code,
                )
            )
        ).scalar_one_or_none()
        if sig is None:
            raise AppError(
                code="webrtc_signal_not_found",
                title="Live Session Not Found",
                detail="No active live offer matches this session code.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        sig.camera_answer_sdp = payload.answer_sdp
        sig.camera_ice_candidates = list(payload.ice_candidates)
        sig.status = "answered"
        await db.flush()
        return WebRTCSignalResponse.model_validate(sig)


# ---------------------------------------------------------------------------
# Solution 2: Zero-Docker CAFFÉA Bridge (6-Digit Pairing + ONVIF + Cloud Sync)
# ---------------------------------------------------------------------------


def _generate_six_digit_pairing_code() -> str:
    part1 = f"{secrets.randbelow(900) + 100}"
    part2 = f"{secrets.randbelow(900) + 100}"
    return f"{part1}-{part2}"


async def _lookup_bridge_by_token(
    db: AsyncSession, raw_bridge_token: str | None
) -> VisionBridgePairing:
    if not raw_bridge_token or not raw_bridge_token.strip():
        raise UnauthorizedError("Missing X-Vision-Bridge-Token header.")
    token_digest = hash_token(raw_bridge_token.strip())
    await db.execute(
        text("SELECT set_config('app.vision_bridge_token_hash', :digest, true)"),
        {"digest": token_digest},
    )
    bridge = (
        await db.execute(
            select(VisionBridgePairing).where(
                VisionBridgePairing.bridge_token_hash == token_digest,
                VisionBridgePairing.status == "paired",
            )
        )
    ).scalar_one_or_none()
    if bridge is None:
        raise UnauthorizedError("Invalid or revoked CAFFÉA Bridge token.")
    return bridge


async def create_bridge_pairing(
    payload: BridgePairingCreateRequest, *, principal: AuthPrincipal
) -> BridgePairingResponse:
    """Create a 6-digit pairing code to link a Zero-Docker CAFFÉA Bridge on the café PC."""
    assert principal.organization_id is not None
    _assert_branch_access(principal, payload.branch_id)
    now = datetime.now(UTC)
    code = _generate_six_digit_pairing_code()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        bridge = VisionBridgePairing(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            pairing_code=code,
            bridge_name=payload.bridge_name.strip(),
            status="pending",
            discovered_cameras=[],
            expires_at=now + timedelta(minutes=30),
        )
        db.add(bridge)
        await db.flush()
        await record_audit_event(
            db,
            action="vision.bridge_pairing_created",
            resource_type="vision_bridge_pairing",
            resource_id=str(bridge.id),
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            actor_user_id=principal.user_id,
            details={"bridge_name": bridge.bridge_name},
        )
        return BridgePairingResponse.model_validate(bridge)


async def list_bridge_pairings(principal: AuthPrincipal) -> list[BridgePairingResponse]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = (
            select(VisionBridgePairing)
            .where(VisionBridgePairing.status != "revoked")
            .order_by(VisionBridgePairing.created_at.desc())
        )
        if not principal.all_branches:
            stmt = stmt.where(VisionBridgePairing.branch_id.in_(principal.allowed_branch_ids))
        rows = list((await db.execute(stmt)).scalars().all())
        return [BridgePairingResponse.model_validate(r) for r in rows]


async def revoke_bridge_pairing(
    bridge_id: uuid.UUID, *, principal: AuthPrincipal
) -> dict[str, str]:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        bridge = (
            await db.execute(
                select(VisionBridgePairing).where(VisionBridgePairing.id == bridge_id)
            )
        ).scalar_one_or_none()
        if bridge is None:
            raise AppError(
                code="bridge_not_found",
                title="Bridge Not Found",
                detail="The requested CAFFÉA Bridge was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        _assert_branch_access(principal, bridge.branch_id)
        bridge.status = "revoked"
        bridge.bridge_token_hash = None
        bridge.bridge_token_prefix = None
        await db.flush()
        return {"status": "revoked", "bridge_id": str(bridge_id)}


async def claim_bridge_pairing(
    payload: BridgeClaimPairingRequest,
) -> BridgeClaimPairingResponse:
    """Exchange a 6-digit pairing code once for a permanent revocable bridge token."""
    raw_digits = "".join(ch for ch in payload.pairing_code if ch.isdigit())
    normalized = (
        f"{raw_digits[:3]}-{raw_digits[3:6]}"
        if len(raw_digits) == 6
        else payload.pairing_code.strip()
    )
    now = datetime.now(UTC)
    raw_token = f"brg_{generate_opaque_token(32)}"
    token_digest = hash_token(raw_token)
    token_prefix = raw_token[:12]

    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.vision_bridge_pairing_code', :code, true)"),
            {"code": normalized},
        )
        bridge = (
            await db.execute(
                select(VisionBridgePairing).where(
                    VisionBridgePairing.pairing_code == normalized,
                    VisionBridgePairing.status == "pending",
                )
            )
        ).scalar_one_or_none()
        if bridge is None or bridge.expires_at < now:
            raise UnauthorizedError("Invalid or expired 6-digit pairing code.")

        await apply_rls_tenant_scope(db, bridge.organization_id)
        bridge.status = "paired"
        bridge.bridge_token_hash = token_digest
        bridge.bridge_token_prefix = token_prefix
        bridge.software_version = payload.software_version[:64]
        bridge.last_seen_at = now
        await db.flush()
        return BridgeClaimPairingResponse(
            bridge_id=bridge.id,
            branch_id=bridge.branch_id,
            bridge_name=bridge.bridge_name,
            bridge_token=raw_token,
            api_base_url="https://caffea-ma.vercel.app/api/v1",
        )


async def report_bridge_discovered_cameras(
    payload: BridgeDiscoveredReportRequest, *, raw_bridge_token: str | None
) -> dict[str, object]:
    """Store LAN cameras auto-discovered via ONVIF so the café owner adds them in 1 click."""
    now = datetime.now(UTC)
    async with db_session() as db:
        bridge = await _lookup_bridge_by_token(db, raw_bridge_token)
        await apply_rls_tenant_scope(db, bridge.organization_id)
        bridge.discovered_cameras = [c.model_dump() for c in payload.cameras]
        bridge.software_version = payload.software_version[:64]
        bridge.last_seen_at = now
        await db.flush()
        return {"status": "ok", "discovered_count": len(payload.cameras)}


async def get_bridge_desired_state(
    *, raw_bridge_token: str | None
) -> BridgeDesiredStateResponse:
    """Return all active branch cameras with local RTSP URLs for zero-touch remote cloud sync."""
    now = datetime.now(UTC)
    settings = get_settings()
    master_secret = settings.secret_key.get_secret_value()
    async with db_session() as db:
        bridge = await _lookup_bridge_by_token(db, raw_bridge_token)
        await apply_rls_tenant_scope(db, bridge.organization_id)
        bridge.last_seen_at = now
        rows = list(
            (
                await db.execute(
                    select(CameraDevice).where(
                        CameraDevice.branch_id == bridge.branch_id,
                        CameraDevice.status == "active",
                        CameraDevice.cndp_review_acknowledged.is_(True),
                        CameraDevice.public_signage_confirmed.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        items: list[BridgeDesiredCameraItem] = []
        for cam in rows:
            if not cam.rtsp_url_encrypted:
                continue
            try:
                decrypted = decrypt_secret(cam.rtsp_url_encrypted, master_secret=master_secret)
            except ValueError:
                continue
            items.append(
                BridgeDesiredCameraItem(
                    camera_id=cam.id,
                    name=cam.name,
                    status=cam.status,
                    rtsp_url=decrypted,
                    enabled_modules=list(cam.enabled_modules),
                    zones=list(cam.zones),
                    privacy_mask_zones=list(cam.privacy_mask_zones),
                )
            )
        await db.flush()
        return BridgeDesiredStateResponse(
            bridge_id=bridge.id,
            branch_id=bridge.branch_id,
            server_time=now,
            cameras=items,
        )


async def ingest_bridge_camera_event(
    camera_id: uuid.UUID,
    payload: EdgeVisionIngestRequest,
    *,
    raw_bridge_token: str | None,
) -> EdgeVisionIngestAckResponse:
    """Ingest anonymized telemetry from a paired Zero-Docker Bridge (no per-camera token needed)."""
    now = datetime.now(UTC)
    captured_at = payload.captured_at or now
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=UTC)

    async with db_session() as db:
        bridge = await _lookup_bridge_by_token(db, raw_bridge_token)
        await apply_rls_tenant_scope(db, bridge.organization_id)
        bridge.last_seen_at = now
        camera = (
            await db.execute(
                select(CameraDevice).where(
                    CameraDevice.id == camera_id,
                    CameraDevice.branch_id == bridge.branch_id,
                )
            )
        ).scalar_one_or_none()
        if camera is None or camera.status == "disabled":
            raise ForbiddenError("Camera not found or no longer active on this branch.")
        return await _record_vision_event_for_camera(
            db,
            camera,
            payload,
            now=now,
            captured_at=captured_at,
            software_version=bridge.software_version or "caffea-bridge-1.0",
        )


# ---------------------------------------------------------------------------
# Unified Live Cafe Operations Correlation (Vision + POS + Tables/QR + Shifts + Stock)
# ---------------------------------------------------------------------------

VALID_CAMERA_ROLES: frozenset[str] = frozenset(
    {"entrance", "seating", "counter", "till_area", "multi_purpose"}
)
VALID_VISION_MODULES: frozenset[str] = frozenset(
    {"people_counting", "occupancy_intelligence", "counter_eye", "smart_till_check"}
)


def _parse_hhmm_simple(raw: object) -> tuple[int, int] | None:
    if not isinstance(raw, str):
        return None
    parts = raw.strip().split(":")
    if len(parts) < 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except ValueError:
        return None
    return None


def _employee_on_duty_now(emp: EmployeeProfile, local_now: datetime) -> bool:
    """Check whether an employee's saved schedule JSON covers the current local day & hour."""
    sched = emp.schedule if isinstance(emp.schedule, dict) else {}
    work_days = sched.get("work_days")
    if isinstance(work_days, list) and work_days:
        today_key = DAY_KEYS[local_now.weekday()]
        if today_key not in [str(d).lower() for d in work_days]:
            return False
    start_hm = _parse_hhmm_simple(sched.get("work_start"))
    end_hm = _parse_hhmm_simple(sched.get("work_end"))
    if start_hm is None or end_hm is None:
        return True
    cur = (local_now.hour, local_now.minute)
    if start_hm <= end_hm:
        return start_hm <= cur <= end_hm
    return cur >= start_hm or cur <= end_hm


def _match_zone_server_and_replacement(
    zone: str,
    shifts: list[WorkforceShift],
    employees_by_id: dict[uuid.UUID, EmployeeProfile],
    now: datetime,
    all_active_employees: list[EmployeeProfile] | None = None,
) -> tuple[str | None, str | None, str | None]:
    """Match a cafe zone to its active assigned server (shifts + employee schedule) & backup."""
    zone_norm = zone.strip().lower()
    now_t = now.time()

    def _matches_zone_shift(s: WorkforceShift) -> bool:
        emp = employees_by_id.get(s.employee_profile_id)
        emp_zone = ""
        if emp is not None and isinstance(emp.schedule, dict):
            emp_zone = str(emp.schedule.get("assigned_zone") or "")
        dept = emp.department if emp else ""
        haystack = f"{s.role_label} {s.notes or ''} {emp_zone} {dept}".lower()
        return bool(zone_norm) and zone_norm in haystack

    def _is_active_now(s: WorkforceShift) -> bool:
        if s.start_time <= s.end_time:
            return s.start_time <= now_t <= s.end_time
        return now_t >= s.start_time or now_t <= s.end_time

    if shifts:
        zone_shifts = [s for s in shifts if _matches_zone_shift(s)]
        pool = zone_shifts if zone_shifts else shifts

        active_pool = [s for s in pool if _is_active_now(s)]
        primary_shift = active_pool[0] if active_pool else pool[0]
        primary_emp = employees_by_id.get(primary_shift.employee_profile_id)
        primary_name = primary_emp.full_name if primary_emp else "Serveur"
        primary_phone = primary_emp.phone_number if primary_emp else None

        replacement_name: str | None = None
        for candidate in pool + shifts:
            if candidate.employee_profile_id != primary_shift.employee_profile_id:
                rep_emp = employees_by_id.get(candidate.employee_profile_id)
                if rep_emp is not None:
                    replacement_name = rep_emp.full_name
                    break

        if primary_phone or not all_active_employees:
            return primary_name, primary_phone, replacement_name

    # Direct matching against EmployeeProfile schedule & zone assignments (even without shift)
    candidates = [
        e
        for e in (all_active_employees or list(employees_by_id.values()))
        if e.employment_status == "active"
        and (
            not isinstance(e.schedule, dict)
            or e.schedule.get(
                "telegram_alerts_enabled",
                e.schedule.get("whatsapp_alerts_enabled", True),
            )
            is not False
        )
    ]
    if not candidates:
        return None, None, None

    def _emp_zone_match(e: EmployeeProfile) -> bool:
        sched = e.schedule if isinstance(e.schedule, dict) else {}
        assigned = str(sched.get("assigned_zone") or "").strip().lower()
        dept = (e.department or "").strip().lower()
        title = (e.job_title or "").strip().lower()
        counter_match = zone_norm == "comptoir" and any(
            k in title for k in ("barista", "caisse", "comptoir")
        )
        return bool(zone_norm) and (
            zone_norm in assigned
            or (bool(assigned) and assigned in zone_norm)
            or zone_norm in dept
            or counter_match
        )

    zone_emps = [e for e in candidates if _emp_zone_match(e)]
    on_duty_zone = [e for e in zone_emps if _employee_on_duty_now(e, now)]
    on_duty_any = [e for e in candidates if _employee_on_duty_now(e, now)]
    ordered = on_duty_zone or zone_emps or on_duty_any or candidates

    # Prefer someone with a Telegram contact or phone number
    with_contact = [
        e
        for e in ordered
        if (e.phone_number and e.phone_number.strip())
        or (
            isinstance(e.schedule, dict)
            and (
                str(e.schedule.get("telegram_username") or "").strip()
                or str(e.schedule.get("telegram_chat_id") or "").strip()
            )
        )
    ]
    primary = with_contact[0] if with_contact else ordered[0]
    backup = next((e for e in ordered if e.id != primary.id), None)
    return primary.full_name, primary.phone_number, (backup.full_name if backup else None)


def _estimate_category_consumption(
    item: InventoryItem, total_drinks_today: int
) -> float:
    """Estimate daily stock consumption from POS/QR orders for unlinked cafe staples."""
    if total_drinks_today <= 0:
        return 0.0
    cat = f"{item.category} {item.name}".lower()
    unit = item.unit.lower()
    if any(k in cat for k in ("coffee", "cafe", "café", "espresso", "grain", "bean")):
        per_drink = 18.0 if unit in ("g", "gr", "gram") else 0.018
        return round(total_drinks_today * per_drink, 3)
    if any(k in cat for k in ("milk", "lait", "dairy", "avoine", "amande")):
        per_drink = 150.0 if unit == "ml" else 0.15
        return round(total_drinks_today * per_drink, 3)
    if any(k in cat for k in ("cup", "gobelet", "tasse", "pack", "emballage", "lid")):
        return round(float(total_drinks_today), 2)
    if any(k in cat for k in ("sugar", "sucre", "syrup", "sirop")):
        per_drink = 15.0 if unit in ("g", "ml") else 0.015
        return round(total_drinks_today * per_drink, 3)
    return 0.0


def _estimate_packs_remaining(current_qty: float, unit: str) -> float:
    u = unit.lower().strip()
    if u in ("g", "gr", "ml"):
        return round(current_qty / 1000.0, 2)
    if u in ("pcs", "unit", "unite", "unité", "piece", "pièce") and current_qty >= 50:
        return round(current_qty / 50.0, 2)
    return round(current_qty, 2)


def _compute_ai_calibration_status(
    *,
    camera_detections_today: int,
    pos_orders_today: int,
    stored_calibration: Mapping[str, object] | None,
) -> VisionAiCalibrationStatus:
    """Compare Camera AI detections vs POS/QR orders & compute self-calibration drift."""
    cal_map: Mapping[str, object] = stored_calibration or {}
    raw_factor = cal_map.get("calibration_factor", 1.0)
    cal_factor = float(raw_factor) if isinstance(raw_factor, int | float) else 1.0
    cal_factor = max(0.5, min(2.0, round(cal_factor, 3)))

    last_rec_raw = cal_map.get("last_reconciled_at")
    last_rec: datetime | None = None
    if isinstance(last_rec_raw, str):
        try:
            last_rec = datetime.fromisoformat(last_rec_raw)
        except ValueError:
            last_rec = None

    adjusted_cam = round(camera_detections_today * cal_factor)
    if pos_orders_today == 0 and camera_detections_today == 0:
        return VisionAiCalibrationStatus(
            camera_detections_today=0,
            pos_orders_today=0,
            camera_vs_pos_accuracy_pct=100,
            drift_pct=0.0,
            calibration_factor=cal_factor,
            calibration_status="learning_needed",
            last_reconciled_at=last_rec,
            recommendation_fr=(
                "Suivi prêt — la synchronisation automatique démarrera dès les premières "
                "commandes et détections du jour."
            ),
        )

    if camera_detections_today < 3 or pos_orders_today < 3:
        return VisionAiCalibrationStatus(
            camera_detections_today=camera_detections_today,
            pos_orders_today=pos_orders_today,
            camera_vs_pos_accuracy_pct=100,
            drift_pct=0.0,
            calibration_factor=cal_factor,
            calibration_status="learning_needed",
            last_reconciled_at=last_rec,
            recommendation_fr=(
                f"Suivi actif ({pos_orders_today} commande(s), {camera_detections_today} "
                "passage(s) caméra). L'alignement automatique s'active dès 3 détections et "
                "3 commandes."
            ),
        )

    diff = adjusted_cam - pos_orders_today
    drift_pct = round((diff / max(1, pos_orders_today)) * 100.0, 1)
    abs_drift = abs(drift_pct)
    accuracy = max(0, min(100, round(100.0 - min(100.0, abs_drift))))

    status_val: Literal["calibrated", "drift_detected", "learning_needed"]
    if abs_drift >= 20.0:
        status_val = "drift_detected"
        rec_fr = (
            f"Écart de {drift_pct:+.1f} % observé entre les passages salle ({adjusted_cam}) et "
            f"les tickets caisse ({pos_orders_today}). Cliquez sur « Synchroniser & recalibrer » "
            "pour aligner automatiquement le facteur."
        )
    else:
        status_val = "calibrated"
        rec_fr = (
            f"Suivi salle aligné à {accuracy} % avec votre caisse et votre stock "
            f"(facteur x{cal_factor:g})."
        )

    return VisionAiCalibrationStatus(
        camera_detections_today=camera_detections_today,
        pos_orders_today=pos_orders_today,
        camera_vs_pos_accuracy_pct=accuracy,
        drift_pct=drift_pct,
        calibration_factor=cal_factor,
        calibration_status=status_val,
        last_reconciled_at=last_rec,
        recommendation_fr=rec_fr,
    )


async def get_vision_live_operations(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> VisionLiveOperationsResponse:
    """Cross-correlate Vision telemetry with POS orders, QR tables, reservations, shifts & stock."""
    assert principal.organization_id is not None
    if branch_id is not None:
        _assert_branch_access(principal, branch_id)

    now = datetime.now(UTC)
    today = now.date()
    today_start = datetime(today.year, today.month, today.day, tzinfo=UTC)
    res_horizon = now + timedelta(hours=6)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        org_slug = org.slug if org else "caffea"

        tbl_stmt = (
            select(CafeTable)
            .where(CafeTable.is_active.is_(True))
            .order_by(CafeTable.table_number.asc())
        )
        qr_stmt = select(QRCode).where(QRCode.is_active.is_(True))
        ord_stmt = (
            select(Order)
            .where(Order.status.in_(["pending", "preparing", "ready"]))
            .order_by(Order.created_at.asc())
        )
        today_ord_stmt = select(Order).where(
            Order.created_at >= today_start,
            Order.status != "cancelled",
        )
        res_stmt = (
            select(Reservation)
            .where(
                Reservation.status.in_(["pending", "confirmed", "seated"]),
                Reservation.reserved_for >= now - timedelta(hours=1),
                Reservation.reserved_for <= res_horizon,
            )
            .order_by(Reservation.reserved_for.asc())
        )
        shift_stmt = (
            select(WorkforceShift)
            .where(WorkforceShift.shift_date == today)
            .order_by(WorkforceShift.start_time.asc())
        )
        att_stmt = select(AttendanceRecord).where(
            AttendanceRecord.clock_in_at >= now - timedelta(hours=18)
        )
        inv_stmt = (
            select(InventoryItem)
            .where(InventoryItem.is_active.is_(True))
            .order_by(InventoryItem.name.asc())
            .limit(40)
        )
        vis_today_stmt = select(VisionEvent).where(
            VisionEvent.captured_at >= today_start,
            VisionEvent.event_type.in_(["people_count", "counter_eye", "occupancy_snapshot"]),
        ).order_by(VisionEvent.captured_at.desc())
        cam_online_stmt = select(CameraDevice).where(CameraDevice.status == "active")

        if branch_id is not None:
            tbl_stmt = tbl_stmt.where(CafeTable.branch_id == branch_id)
            qr_stmt = qr_stmt.where(QRCode.branch_id == branch_id)
            ord_stmt = ord_stmt.where(Order.branch_id == branch_id)
            today_ord_stmt = today_ord_stmt.where(Order.branch_id == branch_id)
            res_stmt = res_stmt.where(Reservation.branch_id == branch_id)
            shift_stmt = shift_stmt.where(WorkforceShift.branch_id == branch_id)
            att_stmt = att_stmt.where(AttendanceRecord.branch_id == branch_id)
            inv_stmt = inv_stmt.where(InventoryItem.branch_id == branch_id)
            vis_today_stmt = vis_today_stmt.where(VisionEvent.branch_id == branch_id)
            cam_online_stmt = cam_online_stmt.where(CameraDevice.branch_id == branch_id)
        elif not principal.all_branches:
            ids = principal.allowed_branch_ids
            tbl_stmt = tbl_stmt.where(CafeTable.branch_id.in_(ids))
            qr_stmt = qr_stmt.where(QRCode.branch_id.in_(ids))
            ord_stmt = ord_stmt.where(Order.branch_id.in_(ids))
            today_ord_stmt = today_ord_stmt.where(Order.branch_id.in_(ids))
            res_stmt = res_stmt.where(Reservation.branch_id.in_(ids))
            shift_stmt = shift_stmt.where(WorkforceShift.branch_id.in_(ids))
            att_stmt = att_stmt.where(AttendanceRecord.branch_id.in_(ids))
            inv_stmt = inv_stmt.where(InventoryItem.branch_id.in_(ids))
            vis_today_stmt = vis_today_stmt.where(VisionEvent.branch_id.in_(ids))
            cam_online_stmt = cam_online_stmt.where(CameraDevice.branch_id.in_(ids))

        tables = list((await db.execute(tbl_stmt)).scalars().all())
        qr_codes = list((await db.execute(qr_stmt)).scalars().all())
        active_orders = list((await db.execute(ord_stmt)).scalars().all())
        today_orders = list((await db.execute(today_ord_stmt)).scalars().all())
        reservations = list((await db.execute(res_stmt)).scalars().all())
        shifts = list((await db.execute(shift_stmt)).scalars().all())
        attendances = list((await db.execute(att_stmt)).scalars().all())
        inventory_items = list((await db.execute(inv_stmt)).scalars().all())
        vis_today_events = list((await db.execute(vis_today_stmt)).scalars().all())
        active_cams = list((await db.execute(cam_online_stmt)).scalars().all())

        # Real-time camera scene fusion across all active online cameras (last 3 minutes)
        live_cutoff = now - timedelta(minutes=3)
        cameras_online_now = sum(
            1
            for cm in active_cams
            if cm.last_heartbeat_at is not None
            and (
                cm.last_heartbeat_at
                if cm.last_heartbeat_at.tzinfo is not None
                else cm.last_heartbeat_at.replace(tzinfo=UTC)
            )
            >= live_cutoff
        )

        latest_scene_by_cam: dict[uuid.UUID, dict[str, int]] = {}
        last_det_at: datetime | None = None
        vision_drinks_today = 0

        def _meta_int(meta: dict[str, object], key: str) -> int:
            v = meta.get(key)
            return int(v) if isinstance(v, int | float) and v >= 0 else 0

        for ev in vis_today_events:
            ev_ts = (
                ev.captured_at
                if ev.captured_at.tzinfo is not None
                else ev.captured_at.replace(tzinfo=UTC)
            )
            if last_det_at is None or ev_ts > last_det_at:
                last_det_at = ev_ts
            meta = ev.metadata_json if isinstance(ev.metadata_json, dict) else {}
            vision_drinks_today += _meta_int(meta, "drinks_served_delta")

            if ev_ts >= live_cutoff and ev.camera_id not in latest_scene_by_cam:
                # Prefer rich scene counts when present, fallback gracefully to core event columns
                has_rich = any(
                    k in meta
                    for k in ("clients_in_room", "staff_at_counter", "drinks_on_counter")
                )
                if has_rich:
                    latest_scene_by_cam[ev.camera_id] = {
                        "clients_in_room": _meta_int(meta, "clients_in_room"),
                        "clients_at_counter": _meta_int(meta, "clients_at_counter"),
                        "staff_at_counter": _meta_int(meta, "staff_at_counter"),
                        "drinks_on_counter": _meta_int(meta, "drinks_on_counter"),
                        "drinks_in_room": _meta_int(meta, "drinks_in_room"),
                        "tables_occupied_vision": _meta_int(meta, "tables_occupied_vision"),
                        "tables_waiting_service": _meta_int(meta, "tables_waiting_service"),
                        "tables_needing_cleanup": _meta_int(meta, "tables_needing_cleanup"),
                        "stock_containers_visible": _meta_int(meta, "stock_containers_visible"),
                    }
                elif ev.event_type == "occupancy_snapshot":
                    occ = max(0, int(ev.occupancy_count or 0))
                    latest_scene_by_cam[ev.camera_id] = {
                        "clients_in_room": occ,
                        "clients_at_counter": 0,
                        "staff_at_counter": 0,
                        "drinks_on_counter": 0,
                        "drinks_in_room": 0,
                        "tables_occupied_vision": (occ + 1) // 2 if occ > 0 else 0,
                        "tables_waiting_service": 0,
                        "tables_needing_cleanup": 0,
                        "stock_containers_visible": 0,
                    }

        live_fusion = LiveCameraFusionSummary(
            last_detection_at=last_det_at,
            cameras_online_now=cameras_online_now,
            clients_in_room_now=sum(s["clients_in_room"] for s in latest_scene_by_cam.values()),
            clients_at_counter_now=sum(
                s["clients_at_counter"] for s in latest_scene_by_cam.values()
            ),
            staff_at_counter_now=sum(s["staff_at_counter"] for s in latest_scene_by_cam.values()),
            drinks_on_counter_now=sum(
                s["drinks_on_counter"] for s in latest_scene_by_cam.values()
            ),
            drinks_in_room_now=sum(s["drinks_in_room"] for s in latest_scene_by_cam.values()),
            tables_occupied_vision_now=sum(
                s["tables_occupied_vision"] for s in latest_scene_by_cam.values()
            ),
            tables_waiting_service_now=sum(
                s["tables_waiting_service"] for s in latest_scene_by_cam.values()
            ),
            tables_needing_cleanup_now=sum(
                s["tables_needing_cleanup"] for s in latest_scene_by_cam.values()
            ),
            stock_containers_visible_now=sum(
                s["stock_containers_visible"] for s in latest_scene_by_cam.values()
            ),
            vision_drinks_estimated_today=vision_drinks_today,
        )

        cam_detections_today = sum(
            max(0, int(ev.people_in or 0))
            if ev.event_type == "people_count"
            else (max(0, int(ev.queue_length or 0)) if ev.event_type == "counter_eye" else 0)
            for ev in vis_today_events
        )
        raw_prefs: dict[str, Any] = org.business_preferences if org else {}
        raw_cal = raw_prefs.get("vision_ai_calibration")
        stored_cal: Mapping[str, object] | None = raw_cal if isinstance(raw_cal, dict) else None
        ai_calibration = _compute_ai_calibration_status(
            camera_detections_today=cam_detections_today,
            pos_orders_today=len(today_orders),
            stored_calibration=stored_cal,
        )

        today_order_ids = [o.id for o in today_orders]
        order_items_today: list[OrderItem] = []
        if today_order_ids:
            order_items_today = list(
                (
                    await db.execute(
                        select(OrderItem).where(OrderItem.order_id.in_(today_order_ids))
                    )
                )
                .scalars()
                .all()
            )

        all_active_employees = list(
            (
                await db.execute(
                    select(EmployeeProfile).where(EmployeeProfile.employment_status == "active")
                )
            )
            .scalars()
            .all()
        )
        employees_by_id: dict[uuid.UUID, EmployeeProfile] = {
            e.id: e for e in all_active_employees
        }
        emp_ids = {s.employee_profile_id for s in shifts} - set(employees_by_id.keys())
        if emp_ids:
            extra_emps = list(
                (
                    await db.execute(
                        select(EmployeeProfile).where(EmployeeProfile.id.in_(emp_ids))
                    )
                )
                .scalars()
                .all()
            )
            for e in extra_emps:
                employees_by_id[e.id] = e

        hours_st = get_cafe_hours_status(
            org.opening_hours if org else None,
            org.timezone if org else "Africa/Casablanca",
            now,
        )
        local_now = hours_st.local_now

        qr_by_table: dict[uuid.UUID, QRCode] = {
            q.table_id: q for q in qr_codes if q.table_id is not None
        }
        table_by_id: dict[uuid.UUID, CafeTable] = {t.id: t for t in tables}

        order_by_table: dict[uuid.UUID, Order] = {}
        for o in active_orders:
            if o.table_id is not None and o.table_id not in order_by_table:
                order_by_table[o.table_id] = o

        res_by_table: dict[uuid.UUID, Reservation] = {}
        for r in reservations:
            if r.table_id is not None and r.table_id not in res_by_table:
                res_by_table[r.table_id] = r

        alerts: list[LiveOperationalAlertItem] = []

        # Build live table cards with QR print path, dual-verification & zone server
        tables_live: list[LiveTableStatusItem] = []
        tables_available = 0
        tables_occupied = 0
        tables_reserved = 0
        tables_with_qr = 0

        for t in tables:
            qr = qr_by_table.get(t.id)
            if qr is not None:
                tables_with_qr += 1
            active_ord = order_by_table.get(t.id)
            next_res = res_by_table.get(t.id)
            wait_min: int | None = None
            eta_min: int | None = None
            delayed = False
            if active_ord is not None:
                created = (
                    active_ord.created_at
                    if active_ord.created_at.tzinfo is not None
                    else active_ord.created_at.replace(tzinfo=UTC)
                )
                wait_min = max(0, int((now - created).total_seconds() // 60))
                eta_min = 0 if active_ord.status == "ready" else max(2, 8 - wait_min)
                delayed = wait_min >= 10

            eff_status = t.status
            if active_ord is not None and eff_status == "available":
                eff_status = "occupied"
            elif next_res is not None and eff_status == "available":
                eff_status = "reserved"

            if eff_status == "available":
                tables_available += 1
            elif eff_status == "reserved":
                tables_reserved += 1
            else:
                tables_occupied += 1

            srv_name, srv_phone, rep_name = _match_zone_server_and_replacement(
                t.zone, shifts, employees_by_id, local_now, all_active_employees
            )

            dual_status = "libre"
            if delayed:
                dual_status = "commande_en_retard"
            elif active_ord is not None:
                dual_status = "occupée_confirmée"
            elif next_res is not None:
                dual_status = "réservée_confirmée"
            elif eff_status == "occupied":
                dual_status = "occupée_salle"

            if delayed and active_ord is not None:
                alerts.append(
                    LiveOperationalAlertItem(
                        category="table_delay",
                        severity="warning",
                        title=f"Retard livraison — Table {t.table_number}",
                        detail=(
                            f"Commande {active_ord.order_number} ({active_ord.status}) "
                            f"en attente depuis {wait_min} min — Serveur : {srv_name or 'Équipe'}."
                        ),
                        target_server_name=srv_name,
                        target_server_phone=srv_phone,
                    )
                )

            qr_menu_path = (
                f"/fr/menu/{org_slug}?qr={qr.public_code}&table={quote(t.table_number)}"
                if qr is not None
                else f"/fr/menu/{org_slug}?table={quote(t.table_number)}"
            )

            tables_live.append(
                LiveTableStatusItem(
                    table_id=t.id,
                    table_number=t.table_number,
                    zone=t.zone,
                    capacity=t.capacity,
                    status=eff_status,
                    qr_linked=qr is not None,
                    qr_label=qr.label if qr else None,
                    qr_public_code=qr.public_code if qr else None,
                    qr_menu_path=qr_menu_path,
                    active_order_number=active_ord.order_number if active_ord else None,
                    active_order_status=active_ord.status if active_ord else None,
                    active_order_source=active_ord.source if active_ord else None,
                    order_wait_minutes=wait_min,
                    estimated_ready_minutes=eta_min,
                    delivery_delayed=delayed,
                    dual_verified_status=dual_status,
                    assigned_server_name=srv_name,
                    assigned_server_phone=srv_phone,
                    replacement_server_name=rep_name,
                    next_reservation_name=next_res.customer_name if next_res else None,
                    next_reservation_at=next_res.reserved_for if next_res else None,
                    next_reservation_party_size=next_res.party_size if next_res else None,
                )
            )

        # Build live counter/POS order list with zone server & ETA
        counter_orders_live: list[LiveCounterOrderItem] = []
        delayed_orders_count = 0
        for o in active_orders:
            created = (
                o.created_at
                if o.created_at.tzinfo is not None
                else o.created_at.replace(tzinfo=UTC)
            )
            wmin = max(0, int((now - created).total_seconds() // 60))
            is_delayed = wmin >= 10
            if is_delayed:
                delayed_orders_count += 1
            tbl = table_by_id.get(o.table_id) if o.table_id else None
            zone_label = tbl.zone if tbl else "Comptoir"
            srv_name, srv_phone, _ = _match_zone_server_and_replacement(
                zone_label, shifts, employees_by_id, local_now, all_active_employees
            )
            counter_orders_live.append(
                LiveCounterOrderItem(
                    order_id=o.id,
                    order_number=o.order_number,
                    table_number=tbl.table_number if tbl else None,
                    zone=zone_label,
                    assigned_server_name=srv_name,
                    assigned_server_phone=srv_phone,
                    source=o.source,
                    status=o.status,
                    customer_name=o.customer_name,
                    total_amount=str(o.total_amount),
                    currency=o.currency,
                    wait_minutes=wmin,
                    estimated_ready_minutes=0 if o.status == "ready" else max(2, 8 - wmin),
                    is_delayed=is_delayed,
                )
            )

        # Build live Stock & AI Consumption estimates correlated with today's POS/QR orders
        qty_by_product: dict[uuid.UUID, int] = {}
        total_items_sold_today = 0
        for oi in order_items_today:
            total_items_sold_today += int(oi.quantity)
            if oi.product_id is not None:
                qty_by_product[oi.product_id] = qty_by_product.get(oi.product_id, 0) + int(
                    oi.quantity
                )

        effective_drinks_today = max(
            total_items_sold_today, live_fusion.vision_drinks_estimated_today
        )
        hours_elapsed = max(1.0, (now - today_start).total_seconds() / 3600.0)
        stock_live: list[LiveStockConsumptionItem] = []
        low_stock_count = 0
        for item in inventory_items:
            cur_qty = float(item.current_quantity)
            min_lvl = float(item.min_stock_level)
            if item.linked_product_id is not None and item.linked_product_id in qty_by_product:
                consumed = float(qty_by_product[item.linked_product_id])
            else:
                consumed = _estimate_category_consumption(item, effective_drinks_today)

            packs_rem = _estimate_packs_remaining(cur_qty, item.unit)
            proj_hours: float | None = None
            if consumed > 0 and cur_qty > 0:
                burn_per_hour = consumed / hours_elapsed
                if burn_per_hour > 0:
                    proj_hours = round(cur_qty / burn_per_hour, 1)

            st_status: Literal["ok", "low_stock", "critical_stock"] = "ok"
            if cur_qty <= 0 or (min_lvl > 0 and cur_qty <= min_lvl * 0.5):
                st_status = "critical_stock"
                low_stock_count += 1
                alerts.append(
                    LiveOperationalAlertItem(
                        category="stock_low",
                        severity="high",
                        title=f"Stock critique — {item.name}",
                        detail=(
                            f"Il reste {cur_qty:g} {item.unit} (~{packs_rem:g} paquets) "
                            f"pour un seuil min de {min_lvl:g} {item.unit}."
                        ),
                    )
                )
            elif min_lvl > 0 and cur_qty <= min_lvl:
                st_status = "low_stock"
                low_stock_count += 1
                alerts.append(
                    LiveOperationalAlertItem(
                        category="stock_low",
                        severity="warning",
                        title=f"Stock bas — {item.name}",
                        detail=(
                            f"Reste estimé : {cur_qty:g} {item.unit} (~{packs_rem:g} paquets), "
                            f"consommé aujourd'hui : {consumed:g} {item.unit}."
                        ),
                    )
                )

            stock_live.append(
                LiveStockConsumptionItem(
                    item_id=item.id,
                    sku=item.sku,
                    name=item.name,
                    category=item.category,
                    unit=item.unit,
                    storage_location=item.storage_location,
                    current_quantity=cur_qty,
                    min_stock_level=min_lvl,
                    estimated_packs_remaining=packs_rem,
                    estimated_consumed_today=consumed,
                    projected_hours_left=proj_hours,
                    stock_status=st_status,
                )
            )

        # Build staff punctuality (100% factual HR shift vs attendance, zero facial recognition)
        att_by_shift: dict[uuid.UUID, AttendanceRecord] = {
            a.shift_id: a for a in attendances if a.shift_id is not None
        }
        att_by_emp: dict[uuid.UUID, AttendanceRecord] = {
            a.employee_profile_id: a for a in attendances
        }

        staff_live: list[LiveStaffPunctualityItem] = []
        on_time_count = 0
        late_count = 0
        for s in shifts:
            emp = employees_by_id.get(s.employee_profile_id)
            emp_name = emp.full_name if emp else "Membre équipe"
            emp_phone = emp.phone_number if emp else None
            sched_dt = datetime.combine(s.shift_date, s.start_time, tzinfo=UTC)
            att = att_by_shift.get(s.id) or att_by_emp.get(s.employee_profile_id)

            late_min = 0
            p_status: Literal["on_time", "late", "not_clocked_in", "upcoming"] = "upcoming"
            if att is not None:
                cin = (
                    att.clock_in_at
                    if att.clock_in_at.tzinfo is not None
                    else att.clock_in_at.replace(tzinfo=UTC)
                )
                diff_min = int((cin - sched_dt).total_seconds() // 60)
                if diff_min > 5:
                    p_status = "late"
                    late_min = diff_min
                    late_count += 1
                else:
                    p_status = "on_time"
                    on_time_count += 1
            elif now > sched_dt + timedelta(minutes=5):
                p_status = "not_clocked_in"
                late_min = int((now - sched_dt).total_seconds() // 60)
                late_count += 1
                alerts.append(
                    LiveOperationalAlertItem(
                        category="staff",
                        severity="warning",
                        title=f"Pointage en attente — {emp_name}",
                        detail=(
                            f"Shift {s.role_label} prévu à {s.start_time.strftime('%H:%M')} "
                            f"(+{late_min} min sans pointage)."
                        ),
                        target_server_name=emp_name,
                        target_server_phone=emp_phone,
                    )
                )

            staff_live.append(
                LiveStaffPunctualityItem(
                    shift_id=s.id,
                    employee_name=emp_name,
                    employee_phone=emp_phone,
                    role_label=s.role_label,
                    assigned_zone=s.notes or s.role_label,
                    scheduled_start=s.start_time.strftime("%H:%M"),
                    scheduled_end=s.end_time.strftime("%H:%M"),
                    clock_in_at=att.clock_in_at if att else None,
                    punctuality_status=p_status,
                    late_minutes=late_min,
                )
            )

        if live_fusion.clients_at_counter_now > 0 and live_fusion.staff_at_counter_now == 0:
            alerts.insert(
                0,
                LiveOperationalAlertItem(
                    category="counter_pos",
                    severity="high",
                    title="Comptoir sans personnel en direct",
                    detail=(
                        f"{live_fusion.clients_at_counter_now} client(s) détecté(s) au comptoir "
                        "sans personnel visible au poste."
                    ),
                ),
            )
        if live_fusion.drinks_on_counter_now > 0:
            alerts.append(
                LiveOperationalAlertItem(
                    category="counter_pos",
                    severity="info",
                    title=f"{live_fusion.drinks_on_counter_now} boisson(s) prête(s) au comptoir",
                    detail=(
                        "Boissons/tasses repérées sur la zone retrait comptoir — prêtes à servir."
                    ),
                )
            )
        if live_fusion.tables_waiting_service_now > 0:
            alerts.append(
                LiveOperationalAlertItem(
                    category="table_delay",
                    severity="warning",
                    title=(
                        f"{live_fusion.tables_waiting_service_now} "
                        "table(s) en attente de service"
                    ),
                    detail=(
                        "Clients installés en salle sans boisson détectée sur la table — "
                        "envoyer un serveur prendre la commande."
                    ),
                )
            )
        if live_fusion.tables_needing_cleanup_now > 0:
            alerts.append(
                LiveOperationalAlertItem(
                    category="occupancy",
                    severity="info",
                    title=f"{live_fusion.tables_needing_cleanup_now} table(s) à débarrasser",
                    detail=(
                        "Tasses ou bouteilles détectées sans client à proximité — "
                        "table libre à nettoyer."
                    ),
                )
            )

        if ai_calibration.calibration_status == "drift_detected":
            alerts.append(
                LiveOperationalAlertItem(
                    category="counter_pos",
                    severity="warning",
                    title="Auto-calibration IA Caméra recommandée",
                    detail=ai_calibration.recommendation_fr,
                )
            )

        return VisionLiveOperationsResponse(
            generated_at=now,
            organization_slug=org_slug,
            cafe_is_open=hours_st.is_open,
            cafe_hours_label=hours_st.today_label_fr,
            cafe_status_label=hours_st.status_label_fr,
            tables_total=len(tables),
            tables_available=tables_available,
            tables_occupied=tables_occupied,
            tables_reserved=tables_reserved,
            tables_with_qr=tables_with_qr,
            delayed_orders_count=delayed_orders_count,
            active_counter_orders_count=len(counter_orders_live),
            staff_on_time_count=on_time_count,
            staff_late_count=late_count,
            low_stock_count=low_stock_count,
            orders_served_today=len(today_orders),
            ai_calibration=ai_calibration,
            live_camera_fusion=live_fusion,
            tables_live=tables_live,
            counter_orders_live=counter_orders_live,
            stock_consumption_live=stock_live,
            staff_punctuality_live=staff_live,
            operational_alerts=alerts[:14],
        )


async def reconcile_vision_ai_calibration(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> VisionAiCalibrationStatus:
    """Self-calibrate Camera AI against real POS/QR orders & Stock consumption."""
    assert principal.organization_id is not None
    if branch_id is not None:
        _assert_branch_access(principal, branch_id)

    now = datetime.now(UTC)
    today = now.date()
    today_start = datetime(today.year, today.month, today.day, tzinfo=UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise AppError(
                code="org_not_found",
                title="Organization Not Found",
                detail="Active organization could not be loaded.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        ord_stmt = select(Order).where(
            Order.created_at >= today_start,
            Order.status != "cancelled",
        )
        vis_stmt = select(VisionEvent).where(
            VisionEvent.captured_at >= today_start,
            VisionEvent.event_type.in_(["people_count", "counter_eye"]),
        )
        if branch_id is not None:
            ord_stmt = ord_stmt.where(Order.branch_id == branch_id)
            vis_stmt = vis_stmt.where(VisionEvent.branch_id == branch_id)
        elif not principal.all_branches:
            ids = principal.allowed_branch_ids
            ord_stmt = ord_stmt.where(Order.branch_id.in_(ids))
            vis_stmt = vis_stmt.where(VisionEvent.branch_id.in_(ids))

        today_orders = list((await db.execute(ord_stmt)).scalars().all())
        vis_events = list((await db.execute(vis_stmt)).scalars().all())

        pos_count = len(today_orders)
        cam_count = sum(
            max(0, int(ev.people_in or 0))
            if ev.event_type == "people_count"
            else max(0, int(ev.queue_length or 0))
            for ev in vis_events
        )

        new_factor = 1.0
        if cam_count > 0 and pos_count > 0:
            new_factor = max(0.5, min(2.0, round(pos_count / float(cam_count), 3)))

        prefs: dict[str, Any] = dict(org.business_preferences)
        cal_payload: dict[str, Any] = {
            "calibration_factor": new_factor,
            "last_reconciled_at": now.isoformat(),
            "camera_detections_snapshot": cam_count,
            "pos_orders_snapshot": pos_count,
        }
        prefs["vision_ai_calibration"] = cal_payload
        org.business_preferences = prefs
        await db.flush()

        await record_audit_event(
            db,
            action="vision.ai_self_calibrated",
            resource_type="organization",
            resource_id=str(org.id),
            organization_id=principal.organization_id,
            branch_id=branch_id,
            actor_user_id=principal.user_id,
            details=cal_payload,
        )

        return _compute_ai_calibration_status(
            camera_detections_today=cam_count,
            pos_orders_today=pos_count,
            stored_calibration=cal_payload,
        )


def _fallback_camera_calibration(
    name: str, location_label: str, current_role: str
) -> tuple[CameraRole, str, int, list[VisionModule]]:
    """Deterministic scene calibration when no live frame or Gemini key is present."""
    text_hint = f"{name} {location_label} {current_role}".lower()
    if any(k in text_hint for k in ("caisse", "till", "tiroir", "pos")):
        return (
            "till_area",
            "Caméra orientée vers le poste de caisse — suivi de l'attente et contrôle caisse "
            "assisté activés sans reconnaissance faciale.",
            4,
            ["counter_eye", "smart_till_check"],
        )
    if any(k in text_hint for k in ("comptoir", "bar", "counter", "stock", "reserve", "réserve")):
        return (
            "counter",
            "Caméra orientée vers le comptoir et la sortie des commandes — suivi d'attente, "
            "corrélation commandes POS et consommation stock activés.",
            8,
            ["people_counting", "counter_eye"],
        )
    if any(k in text_hint for k in ("salle", "terrasse", "table", "dining", "room", "seating")):
        return (
            "seating",
            "Caméra orientée vers la salle / terrasse — suivi d'occupation des tables, "
            "corrélation réservations et alertes de service activés.",
            24,
            ["people_counting", "occupancy_intelligence"],
        )
    if any(k in text_hint for k in ("entree", "entrée", "porte", "entrance", "door")):
        return (
            "entrance",
            "Caméra orientée vers l'entrée principale — comptage anonyme des entrées/sorties "
            "et détection des pics d'affluence activés.",
            20,
            ["people_counting", "occupancy_intelligence"],
        )
    return (
        "multi_purpose",
        "Caméra polyvalente (salle + comptoir) — comptage clients, occupation des tables "
        "et suivi d'attente au comptoir activés.",
        18,
        ["people_counting", "occupancy_intelligence", "counter_eye"],
    )


async def calibrate_camera_with_ai(
    camera_id: uuid.UUID,
    payload: CameraAiCalibrateRequest,
    *,
    principal: AuthPrincipal,
) -> CameraAiCalibrateResponse:
    """Identify a camera's physical zone (counter, room, entrance, till) using Gemini Vision.

    Privacy guarantee (Law 09-08): the optional masked JPEG snapshot is inspected in RAM only
    and immediately discarded — never written to disk, object storage, or database.
    """
    assert principal.organization_id is not None
    settings = get_settings()

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)

        role, summary_fr, capacity, modules = _fallback_camera_calibration(
            camera.name, camera.location_label, camera.camera_role
        )
        provider_used = "deterministic_local"

        api_key_obj = settings.gemini_api_key or settings.assistant_gemini_api_key
        raw_b64 = (payload.masked_frame_jpeg_b64 or "").strip()
        if raw_b64.startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[-1]

        if api_key_obj is not None and len(raw_b64) >= 120:
            gemini_key = api_key_obj.get_secret_value().strip()
            model_name = (settings.gemini_model or "gemini-2.5-flash").removeprefix("models/")
            prompt = (
                "Tu es un assistant de calibration de caméra pour un café/restaurant au Maroc "
                "(sans reconnaissance faciale). Analyse cette image masquée et réponds UNIQUEMENT "
                "en JSON valide avec exactement ces clés : "
                '{"detected_role": "entrance"|"seating"|"counter"|"till_area"|"multi_purpose", '
                '"scene_summary_fr": "1 phrase claire en français décrivant la zone filmée", '
                '"estimated_seat_capacity": entier entre 2 et 120, '
                '"recommended_modules": ["people_counting","occupancy_intelligence",'
                '"counter_eye","smart_till_check"]}.'
            )
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{quote(model_name, safe='')}:generateContent"
            )
            req_body = {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": "image/jpeg", "data": raw_b64}},
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.post(
                        url,
                        headers={
                            "x-goog-api-key": gemini_key,
                            "Content-Type": "application/json",
                        },
                        json=req_body,
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    parts = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [])
                    )
                    cand_text = "".join(
                        p.get("text", "")
                        for p in parts
                        if isinstance(p, dict)
                        and isinstance(p.get("text"), str)
                        and not p.get("thought")
                    ).strip()
                    if cand_text.startswith("```"):
                        cand_text = cand_text.strip("`").removeprefix("json").strip()
                    parsed = json.loads(cand_text)
                    cand_role = str(parsed.get("detected_role", "")).strip()
                    if cand_role in VALID_CAMERA_ROLES:
                        role = cast(CameraRole, cand_role)
                    cand_summary = str(parsed.get("scene_summary_fr", "")).strip()
                    if cand_summary:
                        summary_fr = cand_summary[:320]
                    cand_cap = parsed.get("estimated_seat_capacity")
                    if isinstance(cand_cap, int) and 2 <= cand_cap <= 200:
                        capacity = cand_cap
                    cand_mods = parsed.get("recommended_modules")
                    if isinstance(cand_mods, list):
                        clean_mods = [
                            m for m in cand_mods if isinstance(m, str) and m in VALID_VISION_MODULES
                        ]
                        if clean_mods:
                            modules = cast(list[VisionModule], clean_mods)
                    provider_used = f"gemini:{model_name}"
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                # Fall back cleanly to deterministic calibration if Gemini is unreachable
                provider_used = "deterministic_fallback"

        applied = False
        if payload.apply_changes:
            camera.camera_role = role
            camera.enabled_modules = list(modules)
            applied = True
            await db.flush()
            await record_audit_event(
                db,
                action="vision.camera_ai_calibrated",
                resource_type="camera_device",
                resource_id=str(camera.id),
                organization_id=principal.organization_id,
                branch_id=camera.branch_id,
                actor_user_id=principal.user_id,
                details={
                    "detected_role": role,
                    "recommended_modules": modules,
                    "provider_used": provider_used,
                },
            )

        return CameraAiCalibrateResponse(
            camera_id=camera.id,
            detected_role=role,
            scene_summary_fr=summary_fr,
            estimated_seat_capacity=capacity,
            recommended_modules=modules,
            provider_used=provider_used,
            applied=applied,
        )


def _extract_employee_telegram(emp: EmployeeProfile | None) -> tuple[str | None, int | None]:
    if emp is None or not isinstance(emp.schedule, dict):
        return None, None
    tg_user = normalize_telegram_username(
        str(emp.schedule.get("telegram_username") or "").strip() or None
    )
    tg_chat = parse_chat_id(emp.schedule.get("telegram_chat_id"))
    return tg_user, tg_chat


async def dispatch_delay_alert(
    payload: DelayAlertDispatchRequest,
    *,
    principal: AuthPrincipal,
) -> DelayAlertDispatchResponse:
    """Resolve on-duty zone server by schedule, alert owner in-app & dispatch via Telegram."""
    assert principal.organization_id is not None
    settings = get_settings()
    now = datetime.now(UTC)

    resolved_name = payload.server_name
    resolved_phone = payload.server_phone
    resolved_tg_user = normalize_telegram_username(payload.server_telegram_username)
    resolved_tg_chat = parse_chat_id(payload.server_telegram_chat_id)
    cafe_is_open = True
    telegram_api_sent = False

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one_or_none()
        hours_st = get_cafe_hours_status(
            org.opening_hours if org else None,
            org.timezone if org else "Africa/Casablanca",
            now,
        )
        cafe_is_open = hours_st.is_open

        active_emps = list(
            (
                await db.execute(
                    select(EmployeeProfile).where(EmployeeProfile.employment_status == "active")
                )
            )
            .scalars()
            .all()
        )

        # Match explicit server_name to enrich Telegram handle & chat_id from EmployeeProfile
        if resolved_name and (
            not resolved_tg_user or resolved_tg_chat is None or not resolved_phone
        ):
            norm_target = resolved_name.strip().lower()
            matched_emp = next(
                (e for e in active_emps if e.full_name.strip().lower() == norm_target),
                None,
            )
            if matched_emp is not None:
                emp_u, emp_cid = _extract_employee_telegram(matched_emp)
                resolved_tg_user = resolved_tg_user or emp_u
                resolved_tg_chat = resolved_tg_chat if resolved_tg_chat is not None else emp_cid
                if not resolved_phone and matched_emp.phone_number:
                    resolved_phone = matched_emp.phone_number

        # Auto-resolve on-duty server & Telegram contact by table zone + schedule when omitted
        if not resolved_phone and not resolved_tg_user and resolved_tg_chat is None:
            zone_hint = "Comptoir"
            if payload.table_number:
                tbl = (
                    await db.execute(
                        select(CafeTable)
                        .where(CafeTable.table_number.ilike(payload.table_number.strip()))
                        .limit(1)
                    )
                ).scalar_one_or_none()
                zone_hint = tbl.zone if tbl is not None else payload.table_number.strip()
            today_shifts = list(
                (
                    await db.execute(
                        select(WorkforceShift).where(
                            WorkforceShift.shift_date == hours_st.local_now.date()
                        )
                    )
                )
                .scalars()
                .all()
            )
            emp_map = {e.id: e for e in active_emps}
            auto_name, auto_phone, _ = _match_zone_server_and_replacement(
                zone_hint, today_shifts, emp_map, hours_st.local_now, active_emps
            )
            if not resolved_name and auto_name:
                resolved_name = auto_name
            if auto_phone:
                resolved_phone = auto_phone
            if auto_name:
                matched_auto = next(
                    (e for e in active_emps if e.full_name == auto_name),
                    None,
                )
                emp_u, emp_cid = _extract_employee_telegram(matched_auto)
                resolved_tg_user = resolved_tg_user or emp_u
                resolved_tg_chat = resolved_tg_chat if resolved_tg_chat is not None else emp_cid

        table_part = (
            f"Table {payload.table_number}"
            if payload.table_number
            else "Comptoir / Carte QR"
        )
        order_part = f" (Commande {payload.order_number})" if payload.order_number else ""
        server_part = f" — Assignée à {resolved_name}" if resolved_name else ""
        note_part = f" Note : {payload.custom_note.strip()}" if payload.custom_note else ""
        wait_part = (
            f" en attente depuis {payload.wait_minutes} min"
            if payload.wait_minutes > 0
            else " prête à traiter en priorité"
        )

        alert_msg = (
            f"Alerte service CAFFÉA : {table_part}{order_part}{wait_part}"
            f"{server_part}. Merci de prendre en charge rapidement.{note_part}"
        )

        telegram_url = build_telegram_url(
            message=alert_msg,
            username=resolved_tg_user,
            phone=resolved_phone,
        )

        # Direct Telegram Bot API push to server chat_id (and linked owner/manager on real delays)
        if is_bot_push_configured(settings):
            target_chat_ids: list[int] = []
            if resolved_tg_chat is not None:
                target_chat_ids.append(resolved_tg_chat)
            if payload.wait_minutes >= 10 or not target_chat_ids:
                org_prefs = (
                    org.business_preferences
                    if org and isinstance(org.business_preferences, dict)
                    else {}
                )
                for owner_cid in await resolve_owner_telegram_chat_ids(
                    db, organization_id=principal.organization_id, org_prefs=org_prefs
                ):
                    if owner_cid not in target_chat_ids:
                        target_chat_ids.append(owner_cid)
            for cid in target_chat_ids:
                if await send_telegram_text(settings, cid, alert_msg):
                    telegram_api_sent = True

        await create_notification_row(
            db,
            organization_id=principal.organization_id,
            recipient_user_id=principal.user_id,
            branch_id=None,
            category="operations",
            severity="warning",
            channel="in_app",
            title=f"Alerte retard — {table_part}",
            body=alert_msg,
            is_confidential=False,
            resource_route="/vision",
        )
        await record_audit_event(
            db,
            action="vision.delay_alert_dispatched",
            resource_type="vision_alert",
            resource_id=payload.order_number or payload.table_number or "counter",
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={
                "table_number": payload.table_number,
                "order_number": payload.order_number,
                "wait_minutes": payload.wait_minutes,
                "server_name": resolved_name,
                "telegram_ready": bool(telegram_url),
                "telegram_api_sent": telegram_api_sent,
                "cafe_is_open": cafe_is_open,
            },
        )

    return DelayAlertDispatchResponse(
        status="dispatched",
        alert_message_fr=alert_msg,
        telegram_url=telegram_url,
        telegram_api_sent=telegram_api_sent,
        resolved_server_telegram=f"@{resolved_tg_user}" if resolved_tg_user else None,
        whatsapp_url=None,
        resolved_server_name=resolved_name,
        resolved_server_phone=resolved_phone,
        whatsapp_api_sent=False,
        cafe_is_open=cafe_is_open,
    )


_VALID_HD_KINDS: frozenset[str] = frozenset(
    {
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
    }
)

_HD_KIND_DEFAULT_LABEL_FR: dict[str, str] = {
    "client_room": "Client table",
    "client_counter": "Client comptoir",
    "staff_counter": "Employé / Serveur",
    "drink_counter": "Commande comptoir",
    "drink_room": "Boisson table",
    "table_occupied": "Table servie",
    "table_waiting": "Table à servir",
    "table_cleanup": "Table à débarrasser",
    "table_free": "Table libre",
    "stock_item": "Stock bar",
}


def _safe_nonneg_int(val: object, cap: int = 500) -> int:
    if isinstance(val, bool):
        return 0
    if isinstance(val, int | float):
        return max(0, min(cap, round(val)))
    return 0


def _box_iou_1000(a: list[int], b: list[int]) -> float:
    iy1 = max(a[0], b[0])
    ix1 = max(a[1], b[1])
    iy2 = min(a[2], b[2])
    ix2 = min(a[3], b[3])
    inter = max(0, iy2 - iy1) * max(0, ix2 - ix1)
    if inter <= 0:
        return 0.0
    area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / float(area_a + area_b - inter)


def _point_inside_box(py: float, px: float, box: list[int], pad: int = 25) -> bool:
    return (box[0] - pad) <= py <= (box[2] + pad) and (box[1] - pad) <= px <= (box[3] + pad)


def _dedupe_hd_boxes(boxes: list[VisionHdDetectionBox]) -> list[VisionHdDetectionBox]:
    """Remove duplicate/overlapping detections within the same semantic family."""
    person_kinds = {"client_room", "client_counter", "staff_counter"}
    table_kinds = {"table_occupied", "table_waiting", "table_cleanup", "table_free"}
    drink_kinds = {"drink_counter", "drink_room"}

    def _family(kind: str) -> str:
        if kind in person_kinds:
            return "person"
        if kind in table_kinds:
            return "table"
        if kind in drink_kinds:
            return "drink"
        return kind

    ordered = sorted(boxes, key=lambda b: b.confidence, reverse=True)
    kept: list[VisionHdDetectionBox] = []
    for cand in ordered:
        fam = _family(cand.kind)
        if any(
            _family(k.kind) == fam and _box_iou_1000(k.box_2d, cand.box_2d) >= 0.52
            for k in kept
        ):
            continue
        kept.append(cand)
    return kept


_HD_KIND_SYNONYMS: dict[str, HdEntityKind] = {
    "person": "client_room",
    "client": "client_room",
    "customer": "client_room",
    "guest": "client_room",
    "seated_client": "client_room",
    "counter_client": "client_counter",
    "queue_client": "client_counter",
    "staff": "staff_counter",
    "employee": "staff_counter",
    "waiter": "staff_counter",
    "server": "staff_counter",
    "barista": "staff_counter",
    "cashier": "staff_counter",
    "drink": "drink_room",
    "cup": "drink_room",
    "coffee": "drink_room",
    "glass": "drink_room",
    "plate": "drink_room",
    "order": "drink_counter",
    "ready_order": "drink_counter",
    "table": "table_occupied",
    "dining_table": "table_occupied",
    "empty_table": "table_free",
    "dirty_table": "table_cleanup",
    "stock": "stock_item",
    "bottle": "stock_item",
    "inventory": "stock_item",
}

_HD_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "visual_context": {
            "type": "OBJECT",
            "properties": {
                "counter_visible": {"type": "BOOLEAN"},
                "dining_tables_visible": {"type": "BOOLEAN"},
                "stock_shelf_visible": {"type": "BOOLEAN"},
            },
            "required": [
                "counter_visible",
                "dining_tables_visible",
                "stock_shelf_visible",
            ],
        },
        "detections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "box_2d": {
                        "type": "ARRAY",
                        "items": {"type": "INTEGER"},
                    },
                    "kind": {
                        "type": "STRING",
                        "enum": [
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
                        ],
                    },
                    "label_fr": {"type": "STRING"},
                    "confidence": {"type": "NUMBER"},
                },
                "required": ["box_2d", "kind", "label_fr", "confidence"],
            },
        },
        "stock_observations": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "item_label": {"type": "STRING"},
                    "estimated_qty": {"type": "INTEGER"},
                    "level": {
                        "type": "STRING",
                        "enum": ["ok", "low", "critical"],
                    },
                },
                "required": ["item_label", "estimated_qty", "level"],
            },
        },
    },
    "required": ["visual_context", "detections", "stock_observations"],
}


def _normalize_hd_kind(raw: str) -> HdEntityKind | None:
    cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned in _VALID_HD_KINDS:
        return cast(HdEntityKind, cleaned)
    return _HD_KIND_SYNONYMS.get(cleaned)


def _parse_hd_vision_json(
    raw_text: str,
) -> tuple[
    VisionHdSceneSummary,
    list[VisionHdDetectionBox],
    list[VisionHdStockObservation],
    str,
    int,
]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("HD Vision JSON root must be an object.")

    raw_ctx = parsed.get("visual_context")
    vctx: dict[str, Any] = raw_ctx if isinstance(raw_ctx, dict) else {}
    counter_visible = bool(vctx.get("counter_visible", False))
    stock_shelf_visible = bool(vctx.get("stock_shelf_visible", False))

    raw_boxes: list[VisionHdDetectionBox] = []
    raw_dets = parsed.get("detections")
    raw_det_count = len(raw_dets) if isinstance(raw_dets, list) else 0
    if isinstance(raw_dets, list):
        for item in raw_dets[:65]:
            if not isinstance(item, dict):
                continue
            norm_kind = _normalize_hd_kind(str(item.get("kind", "")))
            if norm_kind is None:
                continue
            raw_box = item.get("box_2d")
            if not isinstance(raw_box, list) or len(raw_box) != 4:
                continue
            try:
                floats = [float(v) for v in raw_box]
            except (TypeError, ValueError):
                continue
            # Auto-handle models returning [0..1] normalized floats instead of [0..1000] integers
            scale = 1000.0 if max(floats) <= 1.05 else 1.0
            ymin = max(0, min(1000, round(floats[0] * scale)))
            xmin = max(0, min(1000, round(floats[1] * scale)))
            ymax = max(0, min(1000, round(floats[2] * scale)))
            xmax = max(0, min(1000, round(floats[3] * scale)))
            if ymax <= ymin + 5 or xmax <= xmin + 5:
                continue
            # Ignore anything centered strictly inside the Law 09-08 top street strip (0..9%)
            cy = (ymin + ymax) / 2.0
            if cy < 85 and ymin < 70:
                continue

            raw_conf = item.get("confidence", 0.85)
            conf = float(raw_conf) if isinstance(raw_conf, int | float) else 0.85
            if conf > 1.0:
                conf = conf / 100.0
            conf = max(0.0, min(1.0, round(conf, 2)))
            # Preserve distant people and small distant objects while blocking garbage
            person_kinds_set = {"client_room", "client_counter", "staff_counter"}
            min_conf = 0.30 if norm_kind in person_kinds_set else 0.38
            if conf < min_conf:
                continue

            # Logical visual grounding: never classify as counter/bar stock if no counter is visible
            effective_kind: HdEntityKind = norm_kind
            if not counter_visible:
                if effective_kind == "client_counter":
                    effective_kind = "client_room"
                elif effective_kind == "drink_counter":
                    effective_kind = "drink_room"
            if not counter_visible and not stock_shelf_visible and effective_kind == "stock_item":
                continue

            raw_label = str(item.get("label_fr") or "").strip()[:54]
            if effective_kind != norm_kind or not raw_label:
                label_fr = _HD_KIND_DEFAULT_LABEL_FR[effective_kind]
            else:
                label_fr = raw_label

            raw_boxes.append(
                VisionHdDetectionBox(
                    box_2d=[ymin, xmin, ymax, xmax],
                    kind=effective_kind,
                    label_fr=label_fr,
                    confidence=conf,
                )
            )

    boxes = _dedupe_hd_boxes(raw_boxes)

    # Geometric cross-check: a table with a drink on it is NEVER "table_waiting",
    # and a table with a client seated at it is NEVER "table_free" or "table_cleanup".
    drink_centers = [
        ((b.box_2d[0] + b.box_2d[2]) / 2.0, (b.box_2d[1] + b.box_2d[3]) / 2.0)
        for b in boxes
        if b.kind == "drink_room"
    ]
    client_boxes = [b.box_2d for b in boxes if b.kind == "client_room"]
    reconciled_boxes: list[VisionHdDetectionBox] = []
    for b in boxes:
        if b.kind in {"table_occupied", "table_waiting", "table_cleanup", "table_free"}:
            has_drink_on_table = any(
                _point_inside_box(dy, dx, b.box_2d, pad=35) for dy, dx in drink_centers
            )
            has_client_near_table = any(
                _box_iou_1000(cb, b.box_2d) > 0.04
                or _point_inside_box(
                    (cb[0] + cb[2]) / 2.0, (cb[1] + cb[3]) / 2.0, b.box_2d, pad=70
                )
                for cb in client_boxes
            )
            new_kind: HdEntityKind = b.kind
            if b.kind == "table_waiting" and has_drink_on_table:
                new_kind = "table_occupied"
            elif b.kind in {"table_free", "table_cleanup"} and has_client_near_table:
                new_kind = "table_occupied" if has_drink_on_table else "table_waiting"
            if new_kind != b.kind:
                b = VisionHdDetectionBox(
                    box_2d=b.box_2d,
                    kind=new_kind,
                    label_fr=_HD_KIND_DEFAULT_LABEL_FR[new_kind],
                    confidence=b.confidence,
                )
        reconciled_boxes.append(b)

    boxes = reconciled_boxes

    stock_obs: list[VisionHdStockObservation] = []
    if counter_visible or stock_shelf_visible:
        raw_stock = parsed.get("stock_observations")
        if isinstance(raw_stock, list):
            for s_item in raw_stock[:10]:
                if not isinstance(s_item, dict):
                    continue
                lbl = str(s_item.get("item_label") or "").strip()[:76]
                if not lbl:
                    continue
                qty = _safe_nonneg_int(s_item.get("estimated_qty", 0), cap=500)
                if qty <= 0:
                    continue
                lvl_raw = str(s_item.get("level", "ok")).strip().lower()
                lvl: Literal["ok", "low", "critical"] = (
                    cast(Literal["ok", "low", "critical"], lvl_raw)
                    if lvl_raw in {"ok", "low", "critical"}
                    else "ok"
                )
                stock_obs.append(
                    VisionHdStockObservation(item_label=lbl, estimated_qty=qty, level=lvl)
                )

    # Derive KPI counts 100% strictly from verified grounded detections (zero phantom inflation!)
    clients_in_room = sum(1 for b in boxes if b.kind == "client_room")
    clients_at_counter = sum(1 for b in boxes if b.kind == "client_counter")
    staff_at_counter = sum(1 for b in boxes if b.kind == "staff_counter")
    drinks_on_counter = sum(1 for b in boxes if b.kind == "drink_counter")
    drinks_in_room = sum(1 for b in boxes if b.kind == "drink_room")
    tables_occ = sum(1 for b in boxes if b.kind in {"table_occupied", "table_waiting"})
    tables_wait = sum(1 for b in boxes if b.kind == "table_waiting")
    tables_clean = sum(1 for b in boxes if b.kind == "table_cleanup")
    tables_free = sum(1 for b in boxes if b.kind == "table_free")
    box_stock = sum(1 for b in boxes if b.kind == "stock_item")
    stock_qty_sum = sum(o.estimated_qty for o in stock_obs)
    stock_visible = max(box_stock, stock_qty_sum) if (counter_visible or stock_shelf_visible) else 0

    scene = VisionHdSceneSummary(
        persons_total=clients_in_room + clients_at_counter + staff_at_counter,
        clients_in_room=clients_in_room,
        clients_at_counter=clients_at_counter,
        staff_at_counter=staff_at_counter,
        drinks_on_counter=drinks_on_counter,
        drinks_in_room=drinks_in_room,
        tables_occupied_vision=tables_occ,
        tables_free_vision=tables_free,
        tables_waiting_service=tables_wait,
        tables_needing_cleanup=tables_clean,
        stock_containers_visible=stock_visible,
    )

    # Generate an always-consistent factual French operational summary matching exact counts
    parts_fr: list[str] = []
    if clients_in_room > 0:
        parts_fr.append(
            f"{clients_in_room} client{'s' if clients_in_room > 1 else ''} en salle"
        )
    if clients_at_counter > 0:
        parts_fr.append(
            f"{clients_at_counter} client{'s' if clients_at_counter > 1 else ''} au comptoir"
        )
    if staff_at_counter > 0:
        parts_fr.append(
            f"{staff_at_counter} employé{'s' if staff_at_counter > 1 else ''} visible"
            f"{'s' if staff_at_counter > 1 else ''}"
        )
    if tables_occ > 0 or tables_free > 0:
        occ_s = "s" if tables_occ > 1 else ""
        t_txt = f"{tables_occ} table{occ_s} occupée{occ_s}"
        if tables_wait > 0:
            t_txt += f" (dont {tables_wait} à servir)"
        if tables_clean > 0:
            t_txt += f", {tables_clean} à débarrasser"
        if tables_free > 0:
            t_txt += f", {tables_free} libre{'s' if tables_free > 1 else ''}"
        parts_fr.append(t_txt)
    if drinks_on_counter > 0:
        parts_fr.append(
            f"{drinks_on_counter} commande{'s' if drinks_on_counter > 1 else ''} prête"
            f"{'s' if drinks_on_counter > 1 else ''} au comptoir"
        )
    if drinks_in_room > 0:
        parts_fr.append(
            f"{drinks_in_room} boisson{'s' if drinks_in_room > 1 else ''} sur table"
        )
    if stock_visible > 0:
        parts_fr.append(f"{stock_visible} unité(s) de stock bar visible(s)")

    summary_fr = (
        "Scène vérifiée : " + " · ".join(parts_fr) + "."
        if parts_fr
        else "Aucune présence ni commande active détectée sur cette vue."
    )

    return scene, boxes, stock_obs, summary_fr, raw_det_count


async def _analyze_hd_frame_for_camera(
    db: AsyncSession,
    camera: CameraDevice,
    payload: VisionHdFrameAnalyzeRequest,
    *,
    source_tag: str,
) -> VisionHdFrameAnalyzeResponse:
    """Run high-resolution Gemini Vision spatial detection in RAM only (Law 09-08 compliant).

    Zero disk writes, zero image retention, zero facial recognition or biometrics.
    Immediately persists anonymized operational counts into VisionEvent when auto_ingest=True.
    """
    started = time.perf_counter()
    settings = get_settings()

    raw_b64 = payload.masked_frame_jpeg_b64.strip()
    if raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[-1]

    api_key_obj = settings.gemini_api_key or settings.assistant_gemini_api_key
    if api_key_obj is None and settings.ai_gateway_provider == "gemini":
        api_key_obj = settings.ai_gateway_api_key

    empty_scene = VisionHdSceneSummary()
    if api_key_obj is None or len(raw_b64) < 120:
        return VisionHdFrameAnalyzeResponse(
            camera_id=camera.id,
            provider_used="local_only",
            model_used="none",
            latency_ms=int((time.perf_counter() - started) * 1000),
            ingested_events=0,
            operational_summary_fr=(
                "Analyse IA HD cloud inactive (clé Gemini absente) — mode détecteur local actif."
            ),
            scene=empty_scene,
            detections=[],
            stock_observations=[],
        )

    gemini_key = api_key_obj.get_secret_value().strip()
    configured_model = (settings.gemini_model or "gemini-3.5-flash-lite").removeprefix("models/")
    # Live continuous scan uses fast ~1.1s Gemini 3.5 Flash-Lite (high RPM, zero 429) at
    # MEDIA_RESOLUTION_HIGH (1120 vision tokens). Deep scan button tries Gemini 3.6 Flash first.
    if payload.deep_scan:
        candidate_models = list(
            dict.fromkeys(["gemini-3.6-flash", configured_model, "gemini-3.5-flash-lite"])
        )
    else:
        candidate_models = list(
            dict.fromkeys([configured_model, "gemini-3.5-flash-lite", "gemini-3.6-flash"])
        )

    prompt = (
        "Tu es un système professionnel de vision par ordinateur pour cafés et restaurants "
        "(conformité Loi 09-08 : ZÉRO reconnaissance faciale, ZÉRO nom, ZÉRO biométrie). "
        "Inspecte TOUTE l'image en haute définition : premier plan (1-4 m), plan moyen (4-8 m) "
        "ET arrière-plan éloigné (8-15 m). Détecte CHAQUE personne et objet réel visible, même "
        "petit, loin, de dos, de profil ou partiellement caché derrière une table. "
        "Ignore la bande noire masquée tout en haut.\n\n"
        "1. visual_context :\n"
        "- counter_visible : true UNIQUEMENT si un vrai bar / comptoir de caisse / machine "
        "espresso est visible dans l'image.\n"
        "- dining_tables_visible : true si des tables ou bureaux/places sont visibles.\n"
        "- stock_shelf_visible : true UNIQUEMENT si des étagères de stock, frigo boissons, "
        "briques de lait, bouteilles de sirop, paquets de café ou piles de gobelets de réserve "
        "sont visibles (JAMAIS le verre d'un client sur sa table).\n\n"
        "2. detections — retourne une boîte serrée box_2d=[ymin, xmin, ymax, xmax] (entiers "
        "0..1000) pour CHAQUE élément réellement présent :\n"
        "- client_room ('Client salle' / 'Client table') : TOUTE personne assise à une table "
        "(gauche, centre ou droite) ou debout/en mouvement dans la pièce.\n"
        "- client_counter ('Client comptoir') : UNIQUEMENT si counter_visible=true ET la "
        "personne se tient directement devant le comptoir pour commander ou payer.\n"
        "- staff_counter ('Employé / Serveur') : UNIQUEMENT une personne derrière le comptoir/"
        "machine/caisse, ou en tablier/uniforme de service, ou portant un plateau.\n"
        "- table_occupied ('Table servie') : table avec personne(s) ET boisson/plat dessus.\n"
        "- table_waiting ('Table à servir') : table avec personne(s) SANS boisson ni plat.\n"
        "- table_cleanup ('Table à débarrasser') : table VIDE avec tasses/verres usagés.\n"
        "- table_free ('Table libre') : table VIDE et propre.\n"
        "- drink_counter ('Commande comptoir') : tasse/verre/plateau posé SUR le comptoir "
        "(uniquement si counter_visible=true).\n"
        "- drink_room ('Boisson table') : tasse, verre, bouteille ou plat posé sur une table.\n"
        "- stock_item ('Stock bar') : UNIQUEMENT si stock_shelf_visible=true ou stock derrière "
        "le bar (bouteilles, sirops, lait, café, piles de gobelets)."
    )

    def _build_body(
        with_high_res: bool, with_minimal_thinking: bool, with_schema: bool
    ) -> dict[str, Any]:
        gen_cfg: dict[str, Any] = {
            "temperature": 0.0,
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
        }
        if with_schema:
            gen_cfg["responseSchema"] = _HD_RESPONSE_SCHEMA
        if with_high_res:
            gen_cfg["mediaResolution"] = "MEDIA_RESOLUTION_HIGH"
        if with_minimal_thinking:
            gen_cfg["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
        return {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": raw_b64}},
                    ]
                }
            ],
            "generationConfig": gen_cfg,
        }

    parsed_result: (
        tuple[
            VisionHdSceneSummary,
            list[VisionHdDetectionBox],
            list[VisionHdStockObservation],
            str,
            int,
        ]
        | None
    ) = None
    model_used = candidate_models[0]
    provider_used = "local_fallback"
    last_status = 0

    async with httpx.AsyncClient(timeout=12.0) as client:
        for cand_model in candidate_models:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{quote(cand_model, safe='')}:generateContent"
            )
            headers = {
                "x-goog-api-key": gemini_key,
                "Content-Type": "application/json",
            }
            resp: httpx.Response | None = None
            attempts_cfg = [
                (True, True, True),
                (True, True, False),
                (False, False, False),
            ]
            for with_high_res, with_minimal, with_schema in attempts_cfg:
                try:
                    resp = await client.post(
                        url,
                        headers=headers,
                        json=_build_body(with_high_res, with_minimal, with_schema),
                    )
                    last_status = resp.status_code
                    if resp.status_code in {500, 502, 503, 504}:
                        await asyncio.sleep(0.4)
                        resp = await client.post(
                            url,
                            headers=headers,
                            json=_build_body(with_high_res, with_minimal, with_schema),
                        )
                        last_status = resp.status_code
                except httpx.HTTPError:
                    resp = None
                    break
                if resp.status_code == 400 and (with_high_res or with_minimal or with_schema):
                    continue
                break

            if resp is None or resp.status_code != 200:
                continue

            try:
                data = resp.json()
                parts = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [])
                )
                text_out = "".join(
                    p.get("text", "")
                    for p in parts
                    if isinstance(p, dict)
                    and isinstance(p.get("text"), str)
                    and not p.get("thought")
                ).strip()
                if not text_out:
                    continue
                parsed_result = _parse_hd_vision_json(text_out)
                model_used = cand_model
                provider_used = f"gemini_hd:{cand_model}"
                break
            except (ValueError, KeyError, IndexError, TypeError):
                continue

    if parsed_result is None:
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.warning(
            "vision_hd_analyze_fallback",
            extra={
                "context": {
                    "model": model_used,
                    "status_code": last_status,
                    "latency_ms": latency_ms,
                }
            },
        )
        return VisionHdFrameAnalyzeResponse(
            camera_id=camera.id,
            provider_used="local_fallback",
            model_used=model_used,
            latency_ms=latency_ms,
            ingested_events=0,
            operational_summary_fr=(
                "Analyse cloud HD temporairement indisponible — suivi IA local maintenu."
            ),
            scene=empty_scene,
            detections=[],
            stock_observations=[],
        )

    scene, detections, stock_obs, summary_fr, raw_det_count = parsed_result
    ingested_count = 0

    can_ingest = (
        payload.auto_ingest
        and camera.status == "active"
        and camera.cndp_review_acknowledged
        and camera.public_signage_confirmed
    )

    if can_ingest:
        now = datetime.now(UTC)
        guests_now = scene.clients_in_room + scene.clients_at_counter
        prev_occ = payload.previous_occupancy
        in_delta = max(0, guests_now - prev_occ) if prev_occ is not None else 0
        out_delta = max(0, prev_occ - guests_now) if prev_occ is not None else 0
        prev_drinks = payload.previous_drinks_on_counter
        drinks_delta = (
            max(0, scene.drinks_on_counter - prev_drinks)
            if prev_drinks is not None
            else (scene.drinks_on_counter if scene.drinks_on_counter > 0 else 0)
        )

        # Compute seating capacity from configured zones or default 24
        seating_cap = 24
        for z in camera.zones or []:
            if isinstance(z, dict) and z.get("zone_type") == "seating_area":
                cap_raw = z.get("capacity")
                if isinstance(cap_raw, int) and cap_raw > 0:
                    seating_cap = cap_raw
                    break

        avg_conf_float = (
            sum(d.confidence for d in detections) / len(detections)
            if detections
            else 0.92
        )
        avg_conf = Decimal(f"{avg_conf_float:.2f}")

        scene_meta: dict[str, Any] = {
            "source": source_tag,
            "privacy_mask_applied": True,
            "clients_in_room": scene.clients_in_room,
            "clients_at_counter": scene.clients_at_counter,
            "staff_at_counter": scene.staff_at_counter,
            "drinks_on_counter": scene.drinks_on_counter,
            "drinks_in_room": scene.drinks_in_room,
            "tables_occupied_vision": scene.tables_occupied_vision,
            "tables_free_vision": scene.tables_free_vision,
            "tables_waiting_service": scene.tables_waiting_service,
            "tables_needing_cleanup": scene.tables_needing_cleanup,
            "stock_containers_visible": scene.stock_containers_visible,
            "drinks_served_delta": drinks_delta,
        }

        events_to_record: list[EdgeVisionIngestRequest] = []
        if "occupancy_intelligence" in camera.enabled_modules:
            events_to_record.append(
                EdgeVisionIngestRequest(
                    event_type="occupancy_snapshot",
                    zone_id="z_seating_main",
                    zone_name="Salle Principale",
                    occupancy_count=min(seating_cap, guests_now),
                    occupancy_capacity=seating_cap,
                    confidence=avg_conf,
                    model_name=f"caffea-hd-{model_used}"[:80],
                    edge_node_id=f"hd-{camera.id.hex[:8]}",
                    metadata_json=scene_meta,
                )
            )
        if "people_counting" in camera.enabled_modules and (in_delta > 0 or out_delta > 0):
            events_to_record.append(
                EdgeVisionIngestRequest(
                    event_type="people_count",
                    zone_id="z_seating_main",
                    zone_name="Salle Principale",
                    people_in=in_delta,
                    people_out=out_delta,
                    confidence=avg_conf,
                    model_name=f"caffea-hd-{model_used}"[:80],
                    edge_node_id=f"hd-{camera.id.hex[:8]}",
                    metadata_json=scene_meta,
                )
            )
        if "counter_eye" in camera.enabled_modules:
            events_to_record.append(
                EdgeVisionIngestRequest(
                    event_type="counter_eye",
                    zone_id="z_pickup",
                    zone_name="Retrait Comptoir",
                    counter_stage="pickup",
                    queue_length=scene.clients_at_counter,
                    avg_wait_seconds=45 if scene.clients_at_counter > 0 else 0,
                    confidence=avg_conf,
                    model_name=f"caffea-hd-{model_used}"[:80],
                    edge_node_id=f"hd-{camera.id.hex[:8]}",
                    metadata_json=scene_meta,
                )
            )
        if "smart_till_check" in camera.enabled_modules and scene.staff_at_counter > 0 and (
            scene.clients_at_counter > 0 or scene.drinks_on_counter > 0
        ):
            events_to_record.append(
                EdgeVisionIngestRequest(
                    event_type="smart_till_check",
                    zone_id="z_till",
                    zone_name="Zone Caisse",
                    observed_till_interactions=max(1, scene.drinks_on_counter),
                    window_minutes=5,
                    confidence=avg_conf,
                    model_name=f"caffea-hd-{model_used}"[:80],
                    edge_node_id=f"hd-{camera.id.hex[:8]}",
                    metadata_json=scene_meta,
                )
            )

        for ev_req in events_to_record:
            await _record_vision_event_for_camera(
                db,
                camera,
                ev_req,
                now=now,
                captured_at=now,
                software_version="caffea-hd-vision-3.0",
            )
            ingested_count += 1

    latency_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "vision_hd_analyze_done",
        extra={
            "context": {
                "model": model_used,
                "latency_ms": latency_ms,
                "raw_dets": raw_det_count,
                "detections": len(detections),
                "persons": scene.persons_total,
                "ingested": ingested_count,
            }
        },
    )

    return VisionHdFrameAnalyzeResponse(
        camera_id=camera.id,
        provider_used=provider_used,
        model_used=model_used,
        latency_ms=latency_ms,
        ingested_events=ingested_count,
        operational_summary_fr=summary_fr,
        scene=scene,
        detections=detections,
        stock_observations=stock_obs,
    )


async def analyze_camera_frame_hd(
    camera_id: uuid.UUID,
    payload: VisionHdFrameAnalyzeRequest,
    *,
    principal: AuthPrincipal,
) -> VisionHdFrameAnalyzeResponse:
    """Owner-authenticated HD Vision scene analysis & instant telemetry fusion."""
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)
        return await _analyze_hd_frame_for_camera(
            db, camera, payload, source_tag="owner_hd_vision"
        )


async def analyze_edge_frame_hd(
    payload: VisionHdFrameAnalyzeRequest,
    *,
    raw_edge_token: str | None,
) -> VisionHdFrameAnalyzeResponse:
    """Single-camera QR phone/edge token HD Vision analysis & instant telemetry fusion."""
    if not raw_edge_token or not raw_edge_token.strip():
        raise UnauthorizedError("Missing X-Vision-Edge-Token header.")

    token_digest = hash_token(raw_edge_token.strip())
    async with db_session() as db:
        await db.execute(
            text("SELECT set_config('app.vision_ingest_token_hash', :digest, true)"),
            {"digest": token_digest},
        )
        camera = (
            await db.execute(
                select(CameraDevice).where(CameraDevice.ingest_token_hash == token_digest)
            )
        ).scalar_one_or_none()
        if camera is None:
            raise UnauthorizedError("Invalid or revoked edge ingest token.")

        await apply_rls_tenant_scope(db, camera.organization_id)
        return await _analyze_hd_frame_for_camera(
            db, camera, payload, source_tag="phone_qr_hd_vision"
        )


_FLOORPLAN_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "layout_summary_fr": {"type": "STRING"},
        "counter_detected": {"type": "BOOLEAN"},
        "counter_box_2d": {"type": "ARRAY", "items": {"type": "INTEGER"}},
        "seating_box_2d": {"type": "ARRAY", "items": {"type": "INTEGER"}},
        "till_box_2d": {"type": "ARRAY", "items": {"type": "INTEGER"}},
        "tables": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "table_number": {"type": "STRING"},
                    "zone": {"type": "STRING"},
                    "capacity": {"type": "INTEGER"},
                    "pos_x": {"type": "INTEGER"},
                    "pos_y": {"type": "INTEGER"},
                    "detected_status": {
                        "type": "STRING",
                        "enum": ["available", "occupied", "needs_cleaning"],
                    },
                },
                "required": [
                    "table_number",
                    "zone",
                    "capacity",
                    "pos_x",
                    "pos_y",
                    "detected_status",
                ],
            },
        },
    },
    "required": [
        "layout_summary_fr",
        "counter_detected",
        "counter_box_2d",
        "seating_box_2d",
        "till_box_2d",
        "tables",
    ],
}


def _box2d_to_polygon01(
    raw_box: object, default_poly: list[list[float]]
) -> list[list[float]]:
    if isinstance(raw_box, list) and len(raw_box) == 4:
        try:
            y1 = max(0.02, min(0.98, round(float(raw_box[0]) / 1000.0, 3)))
            x1 = max(0.02, min(0.98, round(float(raw_box[1]) / 1000.0, 3)))
            y2 = max(0.02, min(0.98, round(float(raw_box[2]) / 1000.0, 3)))
            x2 = max(0.02, min(0.98, round(float(raw_box[3]) / 1000.0, 3)))
            if x2 > x1 + 0.04 and y2 > y1 + 0.04:
                return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
        except (TypeError, ValueError):
            pass
    return default_poly


async def generate_ai_cafe_floorplan(
    camera_id: uuid.UUID,
    payload: CameraAiFloorplanRequest,
    *,
    principal: AuthPrincipal,
) -> CameraAiFloorplanResponse:
    """Auto-map the café's counter, till, seating zone & every table via Gemini Vision AI.

    Privacy (Morocco Law 09-08): the photo/frame is analyzed in RAM only and immediately
    discarded — zero images stored on disk, database, or object storage.
    """
    assert principal.organization_id is not None
    settings = get_settings()

    default_counter_poly = [[0.56, 0.22], [0.95, 0.22], [0.95, 0.62], [0.56, 0.62]]
    default_seating_poly = [[0.05, 0.24], [0.54, 0.24], [0.54, 0.94], [0.05, 0.94]]
    default_till_poly = [[0.62, 0.64], [0.95, 0.64], [0.95, 0.92], [0.62, 0.92]]

    raw_b64 = payload.masked_frame_jpeg_b64.strip()
    if raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[-1]

    api_key_obj = settings.gemini_api_key or settings.assistant_gemini_api_key
    configured_model = (settings.gemini_model or "gemini-3.5-flash-lite").removeprefix("models/")
    candidate_models = list(
        dict.fromkeys(["gemini-3.6-flash", configured_model, "gemini-3.5-flash-lite"])
    )

    counter_detected = False
    counter_poly = default_counter_poly
    seating_poly = default_seating_poly
    till_poly = default_till_poly
    detected_tables: list[CameraAiFloorplanTable] = []
    layout_summary_fr = (
        "Plan du café analysé automatiquement : zones comptoir, caisse et tables synchronisées."
    )
    provider_used = "deterministic_fallback"
    model_used = candidate_models[0]

    if api_key_obj is not None and len(raw_b64) >= 120:
        gemini_key = api_key_obj.get_secret_value().strip()
        prompt = (
            "Tu es un architecte d'intérieur IA et ingénieur vision pour cafés et restaurants "
            "(conformité Loi 09-08 : ZÉRO reconnaissance faciale). Analyse cette image réelle du "
            "café pour cartographier automatiquement son plan 2D :\n"
            "1. Identifie s'il y a un comptoir / bar / machine espresso (counter_detected=true) "
            "et sa zone counter_box_2d=[ymin, xmin, ymax, xmax] (entiers 0..1000), ainsi que "
            "till_box_2d (poste de caisse/POS) et seating_box_2d (salle des tables).\n"
            "2. Liste CHAQUE table physique visible dans `tables` (jusqu'à 24 tables), numérotées "
            "proprement T-01, T-02, T-03... selon leur position réelle sur le plan :\n"
            "   - pos_x (0=gauche .. 1000=droite), pos_y (0=haut/fond .. 1000=bas/premier plan)\n"
            "   - zone : ex. 'Salle Principale', 'Terrasse', 'Comptoir', 'Salon VIP'\n"
            "   - capacity : nombre estimé de chaises/places (2, 4, 6, etc.)\n"
            "   - detected_status : 'available' (vide/propre), 'occupied' (clients assis), "
            "ou 'needs_cleaning' (vide avec tasses usagées).\n"
            "3. Rédige layout_summary_fr en 1 ou 2 phrases claires en français décrivant la "
            "disposition détectée (emplacement du comptoir, nombre de tables et zones)."
        )

        def _build_floorplan_body(
            with_high_res: bool, with_minimal: bool, with_schema: bool
        ) -> dict[str, Any]:
            gen_cfg: dict[str, Any] = {
                "temperature": 0.1,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
            }
            if with_schema:
                gen_cfg["responseSchema"] = _FLOORPLAN_RESPONSE_SCHEMA
            if with_high_res:
                gen_cfg["mediaResolution"] = "MEDIA_RESOLUTION_HIGH"
            if with_minimal:
                gen_cfg["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
            return {
                "contents": [
                    {
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": "image/jpeg", "data": raw_b64}},
                        ]
                    }
                ],
                "generationConfig": gen_cfg,
            }

        async with httpx.AsyncClient(timeout=18.0) as client:
            for cand_model in candidate_models:
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{quote(cand_model, safe='')}:generateContent"
                )
                headers = {
                    "x-goog-api-key": gemini_key,
                    "Content-Type": "application/json",
                }
                resp: httpx.Response | None = None
                for with_high_res, with_minimal, with_schema in [
                    (True, True, True),
                    (True, True, False),
                    (False, False, False),
                ]:
                    try:
                        resp = await client.post(
                            url,
                            headers=headers,
                            json=_build_floorplan_body(with_high_res, with_minimal, with_schema),
                        )
                    except httpx.HTTPError:
                        resp = None
                        break
                    if resp.status_code == 400 and (with_high_res or with_minimal or with_schema):
                        continue
                    break

                if resp is None or resp.status_code != 200:
                    continue

                try:
                    data = resp.json()
                    parts = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [])
                    )
                    text_out = "".join(
                        p.get("text", "")
                        for p in parts
                        if isinstance(p, dict)
                        and isinstance(p.get("text"), str)
                        and not p.get("thought")
                    ).strip()
                    if text_out.startswith("```"):
                        text_out = text_out.strip("`").removeprefix("json").strip()
                    parsed = json.loads(text_out)
                    counter_detected = bool(parsed.get("counter_detected", False))
                    counter_poly = _box2d_to_polygon01(
                        parsed.get("counter_box_2d"), default_counter_poly
                    )
                    seating_poly = _box2d_to_polygon01(
                        parsed.get("seating_box_2d"), default_seating_poly
                    )
                    till_poly = _box2d_to_polygon01(
                        parsed.get("till_box_2d"), default_till_poly
                    )
                    cand_summary = str(parsed.get("layout_summary_fr", "")).strip()
                    if cand_summary:
                        layout_summary_fr = cand_summary[:400]

                    raw_tables = parsed.get("tables")
                    seen_nums: set[str] = set()
                    if isinstance(raw_tables, list):
                        for idx, item in enumerate(raw_tables[:24], start=1):
                            if not isinstance(item, dict):
                                continue
                            raw_num = str(item.get("table_number") or f"T-{idx:02d}").strip()[:32]
                            if not raw_num or raw_num.upper() in seen_nums:
                                raw_num = f"T-{idx:02d}"
                            seen_nums.add(raw_num.upper())
                            raw_zone = str(item.get("zone") or "Salle Principale").strip()[:64]
                            raw_cap = _safe_nonneg_int(item.get("capacity"), cap=20)
                            cap = max(1, raw_cap if raw_cap > 0 else 4)
                            px = _safe_nonneg_int(item.get("pos_x"), cap=960)
                            py = _safe_nonneg_int(item.get("pos_y"), cap=960)
                            px = max(40, px)
                            py = max(40, py)
                            raw_st = str(item.get("detected_status") or "available").strip()
                            st: Literal["available", "occupied", "needs_cleaning"] = (
                                cast(Literal["available", "occupied", "needs_cleaning"], raw_st)
                                if raw_st in {"available", "occupied", "needs_cleaning"}
                                else "available"
                            )
                            detected_tables.append(
                                CameraAiFloorplanTable(
                                    table_number=raw_num,
                                    zone=raw_zone or "Salle Principale",
                                    capacity=cap,
                                    pos_x=px,
                                    pos_y=py,
                                    detected_status=st,
                                )
                            )
                    model_used = cand_model
                    provider_used = f"gemini_floorplan:{cand_model}"
                    break
                except (ValueError, KeyError, IndexError, TypeError):
                    continue

    tables_created = 0
    tables_updated = 0
    qr_codes_created = 0
    applied = False

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        camera = await _get_camera_or_404(db, camera_id, principal)

        # If AI found no tables (e.g. close-up or fallback), sync existing branch tables positions
        if not detected_tables and provider_used == "deterministic_fallback":
            layout_summary_fr = (
                "Analyse IA cloud indisponible — zones comptoir et salle par défaut prêtes. "
                "Vérifiez la vue caméra ou rechargez une photo plus large de la salle."
            )

        if payload.apply_to_cafe:
            total_cap = max(12, sum(t.capacity for t in detected_tables) or 24)
            camera.zones = [
                {
                    "zone_id": "z_seating_main",
                    "name": "Salle Principale",
                    "zone_type": "seating_area",
                    "capacity": total_cap,
                    "polygon": seating_poly,
                },
                {
                    "zone_id": "z_pickup",
                    "name": "Retrait Comptoir",
                    "zone_type": "counter_pickup",
                    "polygon": counter_poly,
                },
                {
                    "zone_id": "z_till",
                    "name": "Zone Caisse",
                    "zone_type": "till_area",
                    "polygon": till_poly,
                },
            ]
            if counter_detected and detected_tables:
                camera.camera_role = "multi_purpose"
            elif counter_detected:
                camera.camera_role = "counter"
            elif detected_tables:
                camera.camera_role = "seating"

            existing_tables = list(
                (
                    await db.execute(
                        select(CafeTable).where(CafeTable.branch_id == camera.branch_id)
                    )
                )
                .scalars()
                .all()
            )
            by_norm_num = {t.table_number.strip().upper(): t for t in existing_tables}
            existing_qrs = list(
                (
                    await db.execute(
                        select(QRCode).where(
                            QRCode.branch_id == camera.branch_id,
                            QRCode.is_active.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            tables_with_qr = {q.table_id for q in existing_qrs if q.table_id is not None}

            for dt in detected_tables:
                key = dt.table_number.strip().upper()
                existing_tbl = by_norm_num.get(key)
                if existing_tbl is not None:
                    existing_tbl.zone = dt.zone
                    existing_tbl.capacity = dt.capacity
                    existing_tbl.pos_x = dt.pos_x
                    existing_tbl.pos_y = dt.pos_y
                    if existing_tbl.status != "reserved":
                        existing_tbl.status = dt.detected_status
                    tables_updated += 1
                    target_tbl = existing_tbl
                else:
                    target_tbl = CafeTable(
                        organization_id=principal.organization_id,
                        branch_id=camera.branch_id,
                        table_number=dt.table_number,
                        zone=dt.zone,
                        capacity=dt.capacity,
                        pos_x=dt.pos_x,
                        pos_y=dt.pos_y,
                        status=dt.detected_status,
                    )
                    db.add(target_tbl)
                    await db.flush()
                    by_norm_num[key] = target_tbl
                    tables_created += 1

                if payload.auto_create_qr and target_tbl.id not in tables_with_qr:
                    public_code = generate_opaque_token(18)
                    db.add(
                        QRCode(
                            organization_id=principal.organization_id,
                            branch_id=camera.branch_id,
                            table_id=target_tbl.id,
                            label=f"Table {target_tbl.table_number}",
                            order_mode="dine_in",
                            public_code=public_code,
                            token_hash=hash_token(public_code),
                        )
                    )
                    tables_with_qr.add(target_tbl.id)
                    qr_codes_created += 1

            await db.flush()
            applied = True
            await record_audit_event(
                db,
                action="vision.ai_floorplan_generated",
                resource_type="camera_device",
                resource_id=str(camera.id),
                organization_id=principal.organization_id,
                branch_id=camera.branch_id,
                actor_user_id=principal.user_id,
                details={
                    "provider_used": provider_used,
                    "counter_detected": counter_detected,
                    "detected_tables": len(detected_tables),
                    "tables_created": tables_created,
                    "tables_updated": tables_updated,
                    "qr_codes_created": qr_codes_created,
                },
            )

        return CameraAiFloorplanResponse(
            camera_id=camera.id,
            provider_used=provider_used,
            model_used=model_used,
            layout_summary_fr=layout_summary_fr,
            counter_detected=counter_detected,
            counter_zone_polygon=counter_poly,
            seating_zone_polygon=seating_poly,
            till_zone_polygon=till_poly,
            detected_tables=detected_tables,
            tables_created=tables_created,
            tables_updated=tables_updated,
            qr_codes_created=qr_codes_created,
            applied=applied,
        )
