"""Phase 11 optional edge-first Smart Vision API routes."""

from __future__ import annotations

from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Header, Query, status

from app.api.dependencies import AuthPrincipal, require_permission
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
from app.services import vision_service as svc

router = APIRouter(prefix="/vision", tags=["optional_smart_vision"])


@router.get("/overview", response_model=VisionOverviewResponse)
async def get_vision_overview(
    branch_id: uuid.UUID | None = Query(default=None),
    since: datetime | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("vision.manage")),
) -> VisionOverviewResponse:
    return await svc.get_vision_overview(principal, branch_id=branch_id, since=since)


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
