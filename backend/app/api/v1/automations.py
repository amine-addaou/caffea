"""Phase 9 API routes: controlled idempotent automation workflows & owner notifications."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import AuthPrincipal, require_permission
from app.schemas.phase9 import (
    ExecutionApprovalDecisionRequest,
    NotificationDispatchRequest,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationResponse,
    WorkflowCreateRequest,
    WorkflowExecutionResponse,
    WorkflowResponse,
    WorkflowTriggerRequest,
    WorkflowUpdateRequest,
)
from app.services import automation_service as svc

router = APIRouter(tags=["automations_and_notifications"])


@router.get("/automations/workflows", response_model=list[WorkflowResponse])
async def list_workflows(
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> list[WorkflowResponse]:
    return await svc.list_workflows(principal)


@router.post(
    "/automations/workflows",
    response_model=WorkflowResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workflow(
    payload: WorkflowCreateRequest,
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> WorkflowResponse:
    return await svc.create_workflow(payload, principal=principal)


@router.patch("/automations/workflows/{workflow_id}", response_model=WorkflowResponse)
async def update_workflow(
    workflow_id: uuid.UUID,
    payload: WorkflowUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> WorkflowResponse:
    return await svc.update_workflow(workflow_id, payload, principal=principal)


@router.post(
    "/automations/workflows/{workflow_id}/trigger",
    response_model=WorkflowExecutionResponse,
)
async def trigger_workflow(
    workflow_id: uuid.UUID,
    payload: WorkflowTriggerRequest,
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> WorkflowExecutionResponse:
    return await svc.trigger_workflow(workflow_id, payload, principal=principal)


@router.get("/automations/executions", response_model=list[WorkflowExecutionResponse])
async def list_executions(
    workflow_id: uuid.UUID | None = Query(default=None),
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> list[WorkflowExecutionResponse]:
    return await svc.list_executions(principal, workflow_id=workflow_id)


@router.post(
    "/automations/executions/{execution_id}/decision",
    response_model=WorkflowExecutionResponse,
)
async def decide_execution_approval(
    execution_id: uuid.UUID,
    payload: ExecutionApprovalDecisionRequest,
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> WorkflowExecutionResponse:
    return await svc.decide_execution_approval(execution_id, payload, principal=principal)


# ---------------------------------------------------------------------------
# Notifications & Owner Preferences
# ---------------------------------------------------------------------------


@router.get("/notifications/preferences", response_model=NotificationPreferenceResponse)
async def get_notification_preferences(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> NotificationPreferenceResponse:
    return await svc.get_my_notification_preferences(principal)


@router.put("/notifications/preferences", response_model=NotificationPreferenceResponse)
async def update_notification_preferences(
    payload: NotificationPreferenceUpdateRequest,
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> NotificationPreferenceResponse:
    return await svc.update_my_notification_preferences(payload, principal=principal)


@router.get("/notifications", response_model=list[NotificationResponse])
async def list_my_notifications(
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> list[NotificationResponse]:
    return await svc.list_my_notifications(principal)


@router.post(
    "/notifications/dispatch",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def dispatch_notification(
    payload: NotificationDispatchRequest,
    principal: AuthPrincipal = Depends(require_permission("automation.manage")),
) -> NotificationResponse:
    return await svc.dispatch_notification(payload, principal=principal)


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("org.read")),
) -> NotificationResponse:
    return await svc.mark_notification_read(notification_id, principal=principal)
