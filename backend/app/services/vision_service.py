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

import ipaddress
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlparse

from fastapi import status
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.database.session import apply_rls_tenant_scope, db_session, tenant_scoped_session
from app.models.employees import EmployeeProfile
from app.models.operations import CafeTable, Order, QRCode, Reservation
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
    CameraCndpAckRequest,
    CameraCreateRequest,
    CameraResponse,
    CameraUpdateRequest,
    CameraWithIngestTokenResponse,
    EdgeCameraConfigResponse,
    EdgeHeartbeatAckResponse,
    EdgeHeartbeatRequest,
    EdgeVisionIngestAckResponse,
    EdgeVisionIngestRequest,
    LiveCounterOrderItem,
    LiveOperationalAlertItem,
    LiveStaffPunctualityItem,
    LiveTableStatusItem,
    VisionAlertReviewResponse,
    VisionEventResponse,
    VisionLiveOperationsResponse,
    VisionOverviewResponse,
    VisionReviewDecisionRequest,
    WebRTCAnswerSubmitRequest,
    WebRTCOfferCreateRequest,
    WebRTCSignalResponse,
)
from app.security.encryption import decrypt_secret, encrypt_secret
from app.security.tokens import generate_opaque_token, hash_token
from app.services.audit_service import record_audit_event
from app.services.billing_service import enforce_camera_entitlement

EVENT_TO_MODULE_MAP: dict[str, str] = {
    "people_count": "people_counting",
    "occupancy_snapshot": "occupancy_intelligence",
    "counter_eye": "counter_eye",
    "smart_till_check": "smart_till_check",
}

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
# Unified Live Cafe Operations Correlation (Vision + POS + Tables/QR + Shifts)
# ---------------------------------------------------------------------------


async def get_vision_live_operations(
    principal: AuthPrincipal, *, branch_id: uuid.UUID | None = None
) -> VisionLiveOperationsResponse:
    """Cross-correlate Vision telemetry with live POS orders, QR tables, reservations & shifts."""
    assert principal.organization_id is not None
    if branch_id is not None:
        _assert_branch_access(principal, branch_id)

    now = datetime.now(UTC)
    today = now.date()
    res_horizon = now + timedelta(hours=6)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        # 1. Tables + linked QR codes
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

        if branch_id is not None:
            tbl_stmt = tbl_stmt.where(CafeTable.branch_id == branch_id)
            qr_stmt = qr_stmt.where(QRCode.branch_id == branch_id)
            ord_stmt = ord_stmt.where(Order.branch_id == branch_id)
            res_stmt = res_stmt.where(Reservation.branch_id == branch_id)
            shift_stmt = shift_stmt.where(WorkforceShift.branch_id == branch_id)
            att_stmt = att_stmt.where(AttendanceRecord.branch_id == branch_id)
        elif not principal.all_branches:
            ids = principal.allowed_branch_ids
            tbl_stmt = tbl_stmt.where(CafeTable.branch_id.in_(ids))
            qr_stmt = qr_stmt.where(QRCode.branch_id.in_(ids))
            ord_stmt = ord_stmt.where(Order.branch_id.in_(ids))
            res_stmt = res_stmt.where(Reservation.branch_id.in_(ids))
            shift_stmt = shift_stmt.where(WorkforceShift.branch_id.in_(ids))
            att_stmt = att_stmt.where(AttendanceRecord.branch_id.in_(ids))

        tables = list((await db.execute(tbl_stmt)).scalars().all())
        qr_codes = list((await db.execute(qr_stmt)).scalars().all())
        active_orders = list((await db.execute(ord_stmt)).scalars().all())
        reservations = list((await db.execute(res_stmt)).scalars().all())
        shifts = list((await db.execute(shift_stmt)).scalars().all())
        attendances = list((await db.execute(att_stmt)).scalars().all())

        emp_ids = {s.employee_profile_id for s in shifts}
        employees_by_id: dict[uuid.UUID, EmployeeProfile] = {}
        if emp_ids:
            emp_rows = list(
                (
                    await db.execute(
                        select(EmployeeProfile).where(EmployeeProfile.id.in_(emp_ids))
                    )
                )
                .scalars()
                .all()
            )
            employees_by_id = {e.id: e for e in emp_rows}

        qr_by_table: dict[uuid.UUID, QRCode] = {
            q.table_id: q for q in qr_codes if q.table_id is not None
        }
        table_num_by_id: dict[uuid.UUID, str] = {t.id: t.table_number for t in tables}

        order_by_table: dict[uuid.UUID, Order] = {}
        for o in active_orders:
            if o.table_id is not None and o.table_id not in order_by_table:
                order_by_table[o.table_id] = o

        res_by_table: dict[uuid.UUID, Reservation] = {}
        for r in reservations:
            if r.table_id is not None and r.table_id not in res_by_table:
                res_by_table[r.table_id] = r

        alerts: list[LiveOperationalAlertItem] = []

        # Build live table cards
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
            delayed = False
            if active_ord is not None:
                created = (
                    active_ord.created_at
                    if active_ord.created_at.tzinfo is not None
                    else active_ord.created_at.replace(tzinfo=UTC)
                )
                wait_min = max(0, int((now - created).total_seconds() // 60))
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

            if delayed and active_ord is not None:
                alerts.append(
                    LiveOperationalAlertItem(
                        category="table_delay",
                        severity="warning",
                        title=f"Retard livraison — Table {t.table_number}",
                        detail=(
                            f"Commande {active_ord.order_number} ({active_ord.status}) "
                            f"en attente depuis {wait_min} min."
                        ),
                    )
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
                    active_order_number=active_ord.order_number if active_ord else None,
                    active_order_status=active_ord.status if active_ord else None,
                    active_order_source=active_ord.source if active_ord else None,
                    order_wait_minutes=wait_min,
                    delivery_delayed=delayed,
                    next_reservation_name=next_res.customer_name if next_res else None,
                    next_reservation_at=next_res.reserved_for if next_res else None,
                    next_reservation_party_size=next_res.party_size if next_res else None,
                )
            )

        # Build live counter/POS order list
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
            counter_orders_live.append(
                LiveCounterOrderItem(
                    order_id=o.id,
                    order_number=o.order_number,
                    table_number=table_num_by_id.get(o.table_id) if o.table_id else None,
                    source=o.source,
                    status=o.status,
                    customer_name=o.customer_name,
                    total_amount=str(o.total_amount),
                    currency=o.currency,
                    wait_minutes=wmin,
                    is_delayed=is_delayed,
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
                    )
                )

            staff_live.append(
                LiveStaffPunctualityItem(
                    shift_id=s.id,
                    employee_name=emp_name,
                    role_label=s.role_label,
                    scheduled_start=s.start_time.strftime("%H:%M"),
                    scheduled_end=s.end_time.strftime("%H:%M"),
                    clock_in_at=att.clock_in_at if att else None,
                    punctuality_status=p_status,
                    late_minutes=late_min,
                )
            )

        return VisionLiveOperationsResponse(
            generated_at=now,
            tables_total=len(tables),
            tables_available=tables_available,
            tables_occupied=tables_occupied,
            tables_reserved=tables_reserved,
            tables_with_qr=tables_with_qr,
            delayed_orders_count=delayed_orders_count,
            active_counter_orders_count=len(counter_orders_live),
            staff_on_time_count=on_time_count,
            staff_late_count=late_count,
            tables_live=tables_live,
            counter_orders_live=counter_orders_live,
            staff_punctuality_live=staff_live,
            operational_alerts=alerts[:12],
        )
