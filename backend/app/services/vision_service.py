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
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from fastapi import status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.database.session import apply_rls_tenant_scope, db_session, tenant_scoped_session
from app.models.operations import Order
from app.models.tenant import Branch, Organization
from app.models.vision import CameraDevice, VisionAlertReview, VisionEvent
from app.schemas.phase11 import (
    CameraCndpAckRequest,
    CameraCreateRequest,
    CameraResponse,
    CameraUpdateRequest,
    CameraWithIngestTokenResponse,
    EdgeHeartbeatAckResponse,
    EdgeHeartbeatRequest,
    EdgeVisionIngestAckResponse,
    EdgeVisionIngestRequest,
    VisionAlertReviewResponse,
    VisionEventResponse,
    VisionOverviewResponse,
    VisionReviewDecisionRequest,
)
from app.security.encryption import encrypt_secret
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

        cam_stmt = select(CameraDevice)
        if branch_id is not None:
            cam_stmt = cam_stmt.where(CameraDevice.branch_id == branch_id)
        elif not principal.all_branches:
            cam_stmt = cam_stmt.where(CameraDevice.branch_id.in_(principal.allowed_branch_ids))
        cameras = list((await db.execute(cam_stmt)).scalars().all())

        total_cameras = len(cameras)
        active_cameras = sum(1 for c in cameras if c.status == "active")
        cndp_acked = sum(
            1 for c in cameras if c.cndp_review_acknowledged and c.public_signage_confirmed
        )

        # 24h People Counting aggregate
        pc_stmt = select(
            func.coalesce(func.sum(VisionEvent.people_in), 0),
            func.coalesce(func.sum(VisionEvent.people_out), 0),
        ).where(
            VisionEvent.event_type == "people_count",
            VisionEvent.captured_at >= cutoff_24h,
        )
        if branch_id is not None:
            pc_stmt = pc_stmt.where(VisionEvent.branch_id == branch_id)
        elif not principal.all_branches:
            pc_stmt = pc_stmt.where(VisionEvent.branch_id.in_(principal.allowed_branch_ids))
        pc_row = (await db.execute(pc_stmt)).one()
        people_in_24h = int(pc_row[0] or 0)
        people_out_24h = int(pc_row[1] or 0)

        # Latest Occupancy Snapshot
        occ_stmt = (
            select(VisionEvent)
            .where(
                VisionEvent.event_type == "occupancy_snapshot",
                VisionEvent.captured_at >= cutoff_24h,
            )
            .order_by(VisionEvent.captured_at.desc())
            .limit(1)
        )
        if branch_id is not None:
            occ_stmt = occ_stmt.where(VisionEvent.branch_id == branch_id)
        elif not principal.all_branches:
            occ_stmt = occ_stmt.where(VisionEvent.branch_id.in_(principal.allowed_branch_ids))
        latest_occ = (await db.execute(occ_stmt)).scalar_one_or_none()

        # 24h Counter Eye average wait
        ce_stmt = select(func.avg(VisionEvent.avg_wait_seconds)).where(
            VisionEvent.event_type == "counter_eye",
            VisionEvent.captured_at >= cutoff_24h,
            VisionEvent.avg_wait_seconds.is_not(None),
        )
        if branch_id is not None:
            ce_stmt = ce_stmt.where(VisionEvent.branch_id == branch_id)
        elif not principal.all_branches:
            ce_stmt = ce_stmt.where(VisionEvent.branch_id.in_(principal.allowed_branch_ids))
        avg_wait_raw = (await db.execute(ce_stmt)).scalar_one_or_none()
        avg_wait = round(float(avg_wait_raw)) if avg_wait_raw is not None else None

        # Pending human reviews
        rev_stmt = select(func.count(VisionAlertReview.id)).where(
            VisionAlertReview.status == "pending_human_review"
        )
        if branch_id is not None:
            rev_stmt = rev_stmt.where(VisionAlertReview.branch_id == branch_id)
        elif not principal.all_branches:
            rev_stmt = rev_stmt.where(
                VisionAlertReview.branch_id.in_(principal.allowed_branch_ids)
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
            cndp_review_acknowledged=False,
            public_signage_confirmed=False,
            status="configured",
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

        if events_count == 0 and reviews_count == 0:
            await db.delete(camera)
            mode = "deleted"
        else:
            # Preserve immutable audit history while revoking access & hiding from active UI
            _, revoked_hash, revoked_prefix = _issue_edge_token()
            camera.status = "disabled"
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
        stmt = select(VisionEvent).order_by(VisionEvent.captured_at.desc()).limit(bounded_limit)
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
        stmt = (
            select(VisionAlertReview)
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
