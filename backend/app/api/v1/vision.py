"""Phase 11 optional edge-first Smart Vision API routes."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, status

from app.api.dependencies import AuthPrincipal, require_permission
from app.schemas.phase11 import (
    BridgeClaimPairingRequest,
    BridgeClaimPairingResponse,
    BridgeDesiredStateResponse,
    BridgeDiscoveredReportRequest,
    BridgePairingCreateRequest,
    BridgePairingResponse,
    CameraAiCalibrateRequest,
    CameraAiCalibrateResponse,
    CameraAiFloorplanRequest,
    CameraAiFloorplanResponse,
    CameraCndpAckRequest,
    CameraCreateRequest,
    CameraResponse,
    CameraUpdateRequest,
    CameraWithIngestTokenResponse,
    DelayAlertDispatchRequest,
    DelayAlertDispatchResponse,
    EdgeCameraConfigResponse,
    EdgeHeartbeatAckResponse,
    EdgeHeartbeatRequest,
    EdgeVisionIngestAckResponse,
    EdgeVisionIngestRequest,
    VisionAiCalibrationStatus,
    VisionAlertReviewResponse,
    VisionEventResponse,
    VisionHdFrameAnalyzeRequest,
    VisionHdFrameAnalyzeResponse,
    VisionLiveOperationsResponse,
    VisionOverviewResponse,
    VisionReviewDecisionRequest,
    WebRTCAnswerSubmitRequest,
    WebRTCOfferCreateRequest,
    WebRTCSignalResponse,
)
from app.services import vision_service as svc

router = APIRouter(prefix="/vision", tags=["optional_smart_vision"])


@router.get("/overview", response_model=VisionOverviewResponse)
async def get_vision_overview(
    branch_id: uuid.UUID | None = Query(default=None),
    since: datetime | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionOverviewResponse:
    return await svc.get_vision_overview(principal, branch_id=branch_id, since=since)


@router.get("/live-operations", response_model=VisionLiveOperationsResponse)
async def get_vision_live_operations(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionLiveOperationsResponse:
    return await svc.get_vision_live_operations(principal, branch_id=branch_id)


@router.post(
    "/cameras/{camera_id}/ai-calibrate",
    response_model=CameraAiCalibrateResponse,
)
async def calibrate_camera_with_ai(
    camera_id: uuid.UUID,
    payload: CameraAiCalibrateRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraAiCalibrateResponse:
    return await svc.calibrate_camera_with_ai(camera_id, payload, principal=principal)


@router.post(
    "/cameras/{camera_id}/ai-floorplan",
    response_model=CameraAiFloorplanResponse,
)
async def generate_ai_cafe_floorplan(
    camera_id: uuid.UUID,
    payload: CameraAiFloorplanRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraAiFloorplanResponse:
    return await svc.generate_ai_cafe_floorplan(camera_id, payload, principal=principal)


@router.post(
    "/cameras/{camera_id}/analyze-frame",
    response_model=VisionHdFrameAnalyzeResponse,
)
async def analyze_camera_frame_hd(
    camera_id: uuid.UUID,
    payload: VisionHdFrameAnalyzeRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionHdFrameAnalyzeResponse:
    return await svc.analyze_camera_frame_hd(camera_id, payload, principal=principal)


@router.post(
    "/edge/analyze-frame",
    response_model=VisionHdFrameAnalyzeResponse,
)
async def analyze_edge_frame_hd(
    payload: VisionHdFrameAnalyzeRequest,
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> VisionHdFrameAnalyzeResponse:
    return await svc.analyze_edge_frame_hd(payload, raw_edge_token=x_vision_edge_token)


@router.post(
    "/alerts/notify-delay",
    response_model=DelayAlertDispatchResponse,
)
async def dispatch_delay_alert(
    payload: DelayAlertDispatchRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> DelayAlertDispatchResponse:
    return await svc.dispatch_delay_alert(payload, principal=principal)


@router.post(
    "/ai-calibration/reconcile",
    response_model=VisionAiCalibrationStatus,
)
async def reconcile_vision_ai_calibration(
    branch_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionAiCalibrationStatus:
    return await svc.reconcile_vision_ai_calibration(principal, branch_id=branch_id)


@router.get("/cameras", response_model=list[CameraResponse])
async def list_cameras(
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> list[CameraResponse]:
    return await svc.list_cameras(principal)


@router.post(
    "/cameras",
    response_model=CameraWithIngestTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_camera(
    payload: CameraCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraWithIngestTokenResponse:
    return await svc.create_camera(payload, principal=principal)


@router.patch("/cameras/{camera_id}", response_model=CameraResponse)
async def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraResponse:
    return await svc.update_camera(camera_id, payload, principal=principal)


@router.post("/cameras/{camera_id}/cndp-acknowledge", response_model=CameraResponse)
async def acknowledge_camera_cndp(
    camera_id: uuid.UUID,
    payload: CameraCndpAckRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraResponse:
    return await svc.acknowledge_camera_cndp(camera_id, payload, principal=principal)


@router.delete("/cameras/{camera_id}")
async def delete_camera(
    camera_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> dict[str, str]:
    return await svc.delete_camera(camera_id, principal=principal)


@router.post(
    "/cameras/{camera_id}/rotate-token",
    response_model=CameraWithIngestTokenResponse,
)
async def rotate_camera_token(
    camera_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> CameraWithIngestTokenResponse:
    return await svc.rotate_camera_ingest_token(camera_id, principal=principal)


@router.post(
    "/cameras/{camera_id}/live-ingest",
    response_model=EdgeVisionIngestAckResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_browser_live_vision_event(
    camera_id: uuid.UUID,
    payload: EdgeVisionIngestRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> EdgeVisionIngestAckResponse:
    return await svc.ingest_browser_live_event(camera_id, payload, principal=principal)


@router.post(
    "/edge/ingest",
    response_model=EdgeVisionIngestAckResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_edge_vision_event(
    payload: EdgeVisionIngestRequest,
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> EdgeVisionIngestAckResponse:
    return await svc.ingest_edge_event(payload, raw_edge_token=x_vision_edge_token)


@router.post(
    "/edge/heartbeat",
    response_model=EdgeHeartbeatAckResponse,
)
async def ingest_edge_heartbeat(
    payload: EdgeHeartbeatRequest,
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> EdgeHeartbeatAckResponse:
    return await svc.record_edge_heartbeat(payload, raw_edge_token=x_vision_edge_token)


@router.get("/events", response_model=list[VisionEventResponse])
async def list_vision_events(
    event_type: str | None = Query(default=None),
    camera_id: uuid.UUID | None = Query(default=None),
    since: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> list[VisionEventResponse]:
    return await svc.list_vision_events(
        principal, event_type=event_type, camera_id=camera_id, since=since, limit=limit
    )


@router.get("/reviews", response_model=list[VisionAlertReviewResponse])
async def list_vision_reviews(
    status_filter: str | None = Query(default=None, alias="status"),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> list[VisionAlertReviewResponse]:
    return await svc.list_vision_reviews(principal, status_filter=status_filter)


@router.post("/reviews/{review_id}/decision", response_model=VisionAlertReviewResponse)
async def decide_vision_review(
    review_id: uuid.UUID,
    payload: VisionReviewDecisionRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionAlertReviewResponse:
    return await svc.decide_vision_review(review_id, payload, principal=principal)


# ---------------------------------------------------------------------------
# Solution 1: Phone QR Web Camera & WebRTC P2P Live Signaling
# ---------------------------------------------------------------------------


@router.get("/edge/config", response_model=EdgeCameraConfigResponse)
async def get_edge_camera_config(
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> EdgeCameraConfigResponse:
    return await svc.get_edge_camera_config(raw_edge_token=x_vision_edge_token)


@router.post(
    "/cameras/{camera_id}/webrtc/offer",
    response_model=WebRTCSignalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_webrtc_offer(
    camera_id: uuid.UUID,
    payload: WebRTCOfferCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> WebRTCSignalResponse:
    return await svc.create_webrtc_offer(camera_id, payload, principal=principal)


@router.get(
    "/cameras/{camera_id}/webrtc/{session_code}",
    response_model=WebRTCSignalResponse,
)
async def get_webrtc_signal_status(
    camera_id: uuid.UUID,
    session_code: str,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> WebRTCSignalResponse:
    return await svc.get_webrtc_signal_status(camera_id, session_code, principal=principal)


@router.get("/edge/webrtc/pending", response_model=WebRTCSignalResponse | None)
async def poll_pending_webrtc_offer(
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> WebRTCSignalResponse | None:
    return await svc.poll_pending_webrtc_offer(raw_edge_token=x_vision_edge_token)


@router.post("/edge/webrtc/{session_code}/answer", response_model=WebRTCSignalResponse)
async def submit_webrtc_answer(
    session_code: str,
    payload: WebRTCAnswerSubmitRequest,
    x_vision_edge_token: str | None = Header(default=None, alias="X-Vision-Edge-Token"),
) -> WebRTCSignalResponse:
    return await svc.submit_webrtc_answer(
        session_code, payload, raw_edge_token=x_vision_edge_token
    )


# ---------------------------------------------------------------------------
# Solution 2: Zero-Docker CAFFÉA Bridge (6-Digit Pairing + ONVIF + Cloud Sync)
# ---------------------------------------------------------------------------


@router.post(
    "/bridges/pairing",
    response_model=BridgePairingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_bridge_pairing(
    payload: BridgePairingCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> BridgePairingResponse:
    return await svc.create_bridge_pairing(payload, principal=principal)


@router.get("/bridges", response_model=list[BridgePairingResponse])
async def list_bridge_pairings(
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> list[BridgePairingResponse]:
    return await svc.list_bridge_pairings(principal)


@router.delete("/bridges/{bridge_id}")
async def revoke_bridge_pairing(
    bridge_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> dict[str, str]:
    return await svc.revoke_bridge_pairing(bridge_id, principal=principal)


@router.post("/bridge/pair", response_model=BridgeClaimPairingResponse)
async def claim_bridge_pairing(
    payload: BridgeClaimPairingRequest,
) -> BridgeClaimPairingResponse:
    return await svc.claim_bridge_pairing(payload)


@router.post("/bridge/discovered")
async def report_bridge_discovered_cameras(
    payload: BridgeDiscoveredReportRequest,
    x_vision_bridge_token: str | None = Header(default=None, alias="X-Vision-Bridge-Token"),
) -> dict[str, object]:
    return await svc.report_bridge_discovered_cameras(
        payload, raw_bridge_token=x_vision_bridge_token
    )


@router.get("/bridge/desired-state", response_model=BridgeDesiredStateResponse)
async def get_bridge_desired_state(
    x_vision_bridge_token: str | None = Header(default=None, alias="X-Vision-Bridge-Token"),
) -> BridgeDesiredStateResponse:
    return await svc.get_bridge_desired_state(raw_bridge_token=x_vision_bridge_token)


@router.post(
    "/bridge/cameras/{camera_id}/ingest",
    response_model=EdgeVisionIngestAckResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_bridge_camera_event(
    camera_id: uuid.UUID,
    payload: EdgeVisionIngestRequest,
    x_vision_bridge_token: str | None = Header(default=None, alias="X-Vision-Bridge-Token"),
) -> EdgeVisionIngestAckResponse:
    return await svc.ingest_bridge_camera_event(
        camera_id, payload, raw_bridge_token=x_vision_bridge_token
    )
