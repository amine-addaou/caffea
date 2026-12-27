"""Phase 9 controlled idempotent automation engine & recipient-authorized owner notifications."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.models.automation import (
    AutomationExecution,
    AutomationWorkflow,
    Notification,
    NotificationPreference,
)
from app.models.tenant import Branch, OrganizationMembership, Role, RolePermission
from app.models.workforce_equipment import WorkforceTask
from app.schemas.phase7 import BusinessReportCreateRequest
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
from app.services import analytics_service
from app.services.audit_service import record_audit_event

SEVERITY_RANK: dict[str, int] = {"info": 1, "warning": 2, "critical": 3}
APPROVAL_MANDATORY_ACTIONS: frozenset[str] = frozenset({"draft_purchase_order", "request_approval"})


def _in_quiet_hours(now_utc: datetime, start_hhmm: str | None, end_hhmm: str | None) -> bool:
    if not start_hhmm or not end_hhmm:
        return False
    cur = now_utc.strftime("%H:%M")
    if start_hhmm <= end_hhmm:
        return start_hhmm <= cur <= end_hhmm
    # Overnight window (e.g. 22:00 -> 07:00)
    return cur >= start_hhmm or cur <= end_hhmm


def _evaluate_conditions(
    conditions: dict[str, Any], payload: dict[str, Any], wf_branch_id: uuid.UUID | None
) -> bool:
    """Deterministically evaluate structured workflow conditions against a trigger payload."""
    if (
        wf_branch_id is not None
        and "branch_id" in payload
        and str(payload["branch_id"]) != str(wf_branch_id)
    ):
        return False
    if (
        "min_amount" in conditions
        and "amount" in payload
        and Decimal(str(payload["amount"])) < Decimal(str(conditions["min_amount"]))
    ):
        return False
    if (
        "max_stock_quantity" in conditions
        and "stock_quantity" in payload
        and Decimal(str(payload["stock_quantity"])) > Decimal(str(conditions["max_stock_quantity"]))
    ):
        return False
    if "min_severity" in conditions and "severity" in payload:
        req_rank = SEVERITY_RANK.get(str(conditions["min_severity"]), 1)
        got_rank = SEVERITY_RANK.get(str(payload["severity"]), 1)
        if got_rank < req_rank:
            return False
    return True


async def _get_or_create_pref(
    db: AsyncSession, *, organization_id: uuid.UUID, user_id: uuid.UUID
) -> NotificationPreference:
    pref = (
        await db.execute(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        )
    ).scalar_one_or_none()
    if pref is None:
        pref = NotificationPreference(
            organization_id=organization_id,
            user_id=user_id,
        )
        db.add(pref)
        await db.flush()
    return pref


async def _recipient_authorized_for_confidential(
    db: AsyncSession, *, recipient_user_id: uuid.UUID
) -> bool:
    """Verify recipient holds active membership with confidential reporting/admin permission."""
    stmt = (
        select(OrganizationMembership)
        .options(
            selectinload(OrganizationMembership.role)
            .selectinload(Role.role_permissions)
            .selectinload(RolePermission.permission)
        )
        .where(
            OrganizationMembership.user_id == recipient_user_id,
            OrganizationMembership.status == "active",
        )
    )
    membership = (await db.execute(stmt)).scalar_one_or_none()
    if membership is None:
        return False
    perms = {rp.permission.code for rp in membership.role.role_permissions}
    return bool(perms & {"reports.financial.read", "org.settings.manage"})


async def create_notification_row(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    recipient_user_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    category: str,
    severity: str,
    channel: str,
    title: str | Mapping[str, str],
    body: str | Mapping[str, str],
    is_confidential: bool,
    resource_route: str | None,
) -> Notification:
    """Enforce recipient authorization, quiet hours, severity, opt-out & honest delivery."""
    if is_confidential and not await _recipient_authorized_for_confidential(
        db, recipient_user_id=recipient_user_id
    ):
        raise ForbiddenError(
            "Confidential notifications can only be sent to authorized owners/finance roles."
        )

    pref = await _get_or_create_pref(db, organization_id=organization_id, user_id=recipient_user_id)
    now = datetime.now(UTC)

    delivery_status = "delivered"
    if pref.opted_out and severity != "critical":
        delivery_status = "suppressed_opted_out"
    elif SEVERITY_RANK.get(severity, 1) < SEVERITY_RANK.get(pref.min_severity, 1):
        delivery_status = "suppressed_severity"
    elif severity != "critical" and _in_quiet_hours(
        now, pref.quiet_hours_start, pref.quiet_hours_end
    ):
        delivery_status = "suppressed_quiet_hours"
    elif channel != "in_app":
        # External channels (email, WhatsApp Business Cloud API, SMS, push) require approved
        # external provider credentials and must never pretend live external delivery without them.
        delivery_status = "queued_external_unconfigured"

    title_text = title if isinstance(title, str) else title.get(pref.language, title["en"])
    body_text = body if isinstance(body, str) else body.get(pref.language, body["en"])
    notif = Notification(
        organization_id=organization_id,
        branch_id=branch_id,
        recipient_user_id=recipient_user_id,
        category=category,
        severity=severity,
        channel=channel,
        delivery_status=delivery_status,
        title=title_text.strip()[:180],
        body=body_text.strip()[:2000],
        locale=pref.language,
        is_confidential=is_confidential,
        resource_route=resource_route,
    )
    db.add(notif)
    await db.flush()
    return notif


async def _execute_workflow_action(
    db: AsyncSession,
    *,
    workflow: AutomationWorkflow,
    trigger_payload: dict[str, Any],
    principal: AuthPrincipal,
) -> dict[str, Any]:
    """Run one allowlisted, non-destructive side effect for an approved/live workflow execution."""
    assert principal.organization_id is not None
    cfg = workflow.action_config

    if workflow.action_type in ("notify_owner", "request_approval"):
        # Notify all active owners/admins in this organization
        stmt = (
            select(OrganizationMembership)
            .options(selectinload(OrganizationMembership.role))
            .where(OrganizationMembership.status == "active")
        )
        members = (await db.execute(stmt)).scalars().all()
        owner_ids = [m.user_id for m in members if m.role.slug in ("owner", "general_manager")]
        if not owner_ids:
            owner_ids = [principal.user_id]
        created_ids: list[str] = []
        severity = str(cfg.get("severity", trigger_payload.get("severity", "warning")))
        channel = str(cfg.get("channel", "in_app"))
        title = str(cfg.get("title", f"Automation: {workflow.name}"))
        body = str(
            cfg.get(
                "body",
                f"Workflow '{workflow.name}' ({workflow.trigger_type}) triggered.",
            )
        )
        for uid in owner_ids:
            row = await create_notification_row(
                db,
                organization_id=principal.organization_id,
                recipient_user_id=uid,
                branch_id=workflow.branch_id,
                category=str(cfg.get("category", "automation")),
                severity=severity,
                channel=channel,
                title=title,
                body=body,
                is_confidential=bool(cfg.get("is_confidential", False)),
                resource_route=str(cfg.get("resource_route", "/automations")),
            )
            created_ids.append(str(row.id))
        return {"action": workflow.action_type, "notification_ids": created_ids}

    if workflow.action_type == "create_task":
        target_branch_id = workflow.branch_id
        if target_branch_id is None:
            br = (
                await db.execute(
                    select(Branch)
                    .where(Branch.is_active.is_(True))
                    .order_by(Branch.is_primary.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if br is None:
                raise AppError(
                    code="no_active_branch",
                    title="Branch Required",
                    detail="Cannot create an automated task without an active branch.",
                    status_code=400,
                )
            target_branch_id = br.id
        task = WorkforceTask(
            organization_id=principal.organization_id,
            branch_id=target_branch_id,
            title=str(cfg.get("task_title", f"[Auto] {workflow.name}"))[:180],
            description=str(cfg.get("task_description", f"Trigger: {workflow.trigger_type}")),
            category=str(cfg.get("task_category", "maintenance")),
            priority=str(cfg.get("task_priority", "high")),
            status="pending",
        )
        db.add(task)
        await db.flush()
        return {
            "action": "create_task",
            "task_id": str(task.id),
            "branch_id": str(target_branch_id),
        }

    if workflow.action_type == "generate_report":
        rep = await analytics_service.generate_and_persist_report(
            BusinessReportCreateRequest(
                report_type="operational_summary",
                title=str(cfg.get("report_title", f"Automated Report: {workflow.name}"))[:180],
                period_preset="today",
                branch_id=workflow.branch_id,
            ),
            principal=principal,
        )
        return {"action": "generate_report", "report_id": str(rep.id)}

    # draft_purchase_order: creates a high-priority approval notification linking to Inventory
    notif = await create_notification_row(
        db,
        organization_id=principal.organization_id,
        recipient_user_id=principal.user_id,
        branch_id=workflow.branch_id,
        category="procurement",
        severity="warning",
        channel="in_app",
        title=f"PO Draft Ready for Review: {workflow.name}",
        body=(
            f"Approved automation '{workflow.name}' prepared a purchase reorder proposal. "
            "Review supplier quantities and submit in Inventory."
        ),
        is_confidential=False,
        resource_route="/inventory",
    )
    return {"action": "draft_purchase_order", "review_notification_id": str(notif.id)}


# ---------------------------------------------------------------------------
# Workflows CRUD, Idempotent Trigger & Approval Gate
# ---------------------------------------------------------------------------


async def list_workflows(principal: AuthPrincipal) -> list[WorkflowResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(AutomationWorkflow).order_by(AutomationWorkflow.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [WorkflowResponse.model_validate(r) for r in rows]


async def create_workflow(
    payload: WorkflowCreateRequest, *, principal: AuthPrincipal
) -> WorkflowResponse:
    assert principal.organization_id is not None
    # Force approval gate for procurement drafts & explicit approval requests
    requires_approval = (
        True if payload.action_type in APPROVAL_MANDATORY_ACTIONS else payload.requires_approval
    )
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        wf = AutomationWorkflow(
            organization_id=principal.organization_id,
            branch_id=payload.branch_id,
            name=payload.name.strip(),
            description=payload.description,
            trigger_type=payload.trigger_type,
            conditions=payload.conditions,
            action_type=payload.action_type,
            action_config=payload.action_config,
            requires_approval=requires_approval,
            max_retries=payload.max_retries,
            status="active",
            created_by_user_id=principal.user_id,
        )
        db.add(wf)
        await db.flush()
        await record_audit_event(
            db,
            action="automation.workflow_created",
            resource_type="automation_workflow",
            resource_id=str(wf.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={
                "trigger": wf.trigger_type,
                "action": wf.action_type,
                "requires_approval": wf.requires_approval,
            },
        )
        return WorkflowResponse.model_validate(wf)


async def update_workflow(
    workflow_id: uuid.UUID,
    payload: WorkflowUpdateRequest,
    *,
    principal: AuthPrincipal,
) -> WorkflowResponse:
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        wf = (
            await db.execute(select(AutomationWorkflow).where(AutomationWorkflow.id == workflow_id))
        ).scalar_one_or_none()
        if wf is None:
            raise AppError(
                code="workflow_not_found",
                title="Workflow Not Found",
                detail="Automation workflow does not exist in your organization.",
                status_code=404,
            )
        for k, v in updates.items():
            if k == "requires_approval" and wf.action_type in APPROVAL_MANDATORY_ACTIONS:
                v = True
            setattr(wf, k, v)
        await db.flush()
        return WorkflowResponse.model_validate(wf)


async def trigger_workflow(
    workflow_id: uuid.UUID,
    payload: WorkflowTriggerRequest,
    *,
    principal: AuthPrincipal,
) -> WorkflowExecutionResponse:
    """Execute or dry-run a workflow with strict idempotency deduplication & approval gates."""
    assert principal.organization_id is not None
    idem_key = payload.idempotency_key.strip()
    now = datetime.now(UTC)

    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        # 1. Strict idempotency check: never repeat side effects on duplicate retries!
        existing = (
            await db.execute(
                select(AutomationExecution).where(AutomationExecution.idempotency_key == idem_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            resp = WorkflowExecutionResponse.model_validate(existing)
            resp.deduplicated = True
            return resp

        wf = (
            await db.execute(
                select(AutomationWorkflow)
                .where(AutomationWorkflow.id == workflow_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if wf is None:
            raise AppError(
                code="workflow_not_found",
                title="Workflow Not Found",
                detail="Automation workflow does not exist in your organization.",
                status_code=404,
            )
        if wf.status != "active" and payload.mode == "live":
            raise AppError(
                code="workflow_not_active",
                title="Workflow Not Active",
                detail=f"Workflow is currently '{wf.status}'. Resume it before live execution.",
                status_code=409,
            )

        matched = _evaluate_conditions(wf.conditions, payload.trigger_payload, wf.branch_id)

        if not matched:
            exec_row = AutomationExecution(
                organization_id=principal.organization_id,
                branch_id=wf.branch_id,
                workflow_id=wf.id,
                idempotency_key=idem_key,
                mode=payload.mode,
                status="skipped_conditions",
                trigger_payload=payload.trigger_payload,
                conditions_matched=False,
                action_result={"skipped": True},
                triggered_by_user_id=principal.user_id,
                completed_at=now,
            )
            db.add(exec_row)
            await db.flush()
            return WorkflowExecutionResponse.model_validate(exec_row)

        if payload.mode == "dry_run":
            exec_row = AutomationExecution(
                organization_id=principal.organization_id,
                branch_id=wf.branch_id,
                workflow_id=wf.id,
                idempotency_key=idem_key,
                mode="dry_run",
                status="dry_run_passed",
                trigger_payload=payload.trigger_payload,
                conditions_matched=True,
                action_result={
                    "simulated_action": wf.action_type,
                    "would_require_approval": wf.requires_approval,
                },
                triggered_by_user_id=principal.user_id,
                completed_at=now,
            )
            db.add(exec_row)
            await db.flush()
            return WorkflowExecutionResponse.model_validate(exec_row)

        wf.last_triggered_at = now
        if wf.requires_approval:
            exec_row = AutomationExecution(
                organization_id=principal.organization_id,
                branch_id=wf.branch_id,
                workflow_id=wf.id,
                idempotency_key=idem_key,
                mode="live",
                status="pending_approval",
                trigger_payload=payload.trigger_payload,
                conditions_matched=True,
                action_result={"awaiting_owner_approval": True},
                triggered_by_user_id=principal.user_id,
            )
            db.add(exec_row)
            await db.flush()
            return WorkflowExecutionResponse.model_validate(exec_row)

        result_data = await _execute_workflow_action(
            db, workflow=wf, trigger_payload=payload.trigger_payload, principal=principal
        )
        exec_row = AutomationExecution(
            organization_id=principal.organization_id,
            branch_id=wf.branch_id,
            workflow_id=wf.id,
            idempotency_key=idem_key,
            mode="live",
            status="completed",
            trigger_payload=payload.trigger_payload,
            conditions_matched=True,
            action_result=result_data,
            triggered_by_user_id=principal.user_id,
            completed_at=now,
        )
        db.add(exec_row)
        await db.flush()
        return WorkflowExecutionResponse.model_validate(exec_row)


async def decide_execution_approval(
    execution_id: uuid.UUID,
    payload: ExecutionApprovalDecisionRequest,
    *,
    principal: AuthPrincipal,
) -> WorkflowExecutionResponse:
    """Approve or reject a pending_approval workflow execution exactly once."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        exec_row = (
            await db.execute(
                select(AutomationExecution)
                .where(AutomationExecution.id == execution_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if exec_row is None:
            raise AppError(
                code="execution_not_found",
                title="Execution Not Found",
                detail="Automation execution not found in your organization.",
                status_code=404,
            )
        if exec_row.status != "pending_approval":
            raise AppError(
                code="execution_not_pending",
                title="Not Pending Approval",
                detail=f"Execution is already in status '{exec_row.status}'.",
                status_code=409,
            )

        exec_row.approved_by_user_id = principal.user_id
        exec_row.approved_at = now
        if payload.decision == "reject":
            exec_row.status = "rejected"
            exec_row.completed_at = now
            exec_row.action_result = {"rejected": True, "note": payload.note}
        else:
            wf = (
                await db.execute(
                    select(AutomationWorkflow).where(AutomationWorkflow.id == exec_row.workflow_id)
                )
            ).scalar_one()
            exec_row.action_result = await _execute_workflow_action(
                db,
                workflow=wf,
                trigger_payload=exec_row.trigger_payload,
                principal=principal,
            )
            exec_row.status = "completed"
            exec_row.completed_at = now

        await db.flush()
        await record_audit_event(
            db,
            action=f"automation.execution_{payload.decision}d",
            resource_type="automation_execution",
            resource_id=str(exec_row.id),
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            details={"workflow_id": str(exec_row.workflow_id), "status": exec_row.status},
        )
        return WorkflowExecutionResponse.model_validate(exec_row)


async def list_executions(
    principal: AuthPrincipal, *, workflow_id: uuid.UUID | None = None
) -> list[WorkflowExecutionResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        stmt = select(AutomationExecution).order_by(AutomationExecution.created_at.desc())
        if workflow_id is not None:
            stmt = stmt.where(AutomationExecution.workflow_id == workflow_id)
        rows = (await db.execute(stmt.limit(80))).scalars().all()
        return [WorkflowExecutionResponse.model_validate(r) for r in rows]


# ---------------------------------------------------------------------------
# Notification Preferences & Inbox
# ---------------------------------------------------------------------------


async def get_my_notification_preferences(
    principal: AuthPrincipal,
) -> NotificationPreferenceResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        pref = await _get_or_create_pref(
            db, organization_id=principal.organization_id, user_id=principal.user_id
        )
        return NotificationPreferenceResponse.model_validate(pref)


async def update_my_notification_preferences(
    payload: NotificationPreferenceUpdateRequest, *, principal: AuthPrincipal
) -> NotificationPreferenceResponse:
    assert principal.organization_id is not None
    updates = payload.model_dump(exclude_unset=True)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        pref = await _get_or_create_pref(
            db, organization_id=principal.organization_id, user_id=principal.user_id
        )
        for k, v in updates.items():
            setattr(pref, k, v)
        await db.flush()
        return NotificationPreferenceResponse.model_validate(pref)


async def dispatch_notification(
    payload: NotificationDispatchRequest, *, principal: AuthPrincipal
) -> NotificationResponse:
    assert principal.organization_id is not None
    recipient_id = payload.recipient_user_id or principal.user_id
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        # Ensure recipient belongs to this organization
        member = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == recipient_id,
                    OrganizationMembership.status == "active",
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise ForbiddenError(
                "Notifications cannot be dispatched to external or inactive users."
            )
        row = await create_notification_row(
            db,
            organization_id=principal.organization_id,
            recipient_user_id=recipient_id,
            branch_id=payload.branch_id,
            category=payload.category,
            severity=payload.severity,
            channel=payload.channel,
            title=payload.title,
            body=payload.body,
            is_confidential=payload.is_confidential,
            resource_route=payload.resource_route,
        )
        return NotificationResponse.model_validate(row)


async def list_my_notifications(principal: AuthPrincipal) -> list[NotificationResponse]:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(Notification)
                    .where(Notification.recipient_user_id == principal.user_id)
                    .order_by(Notification.created_at.desc())
                    .limit(60)
                )
            )
            .scalars()
            .all()
        )
        return [NotificationResponse.model_validate(r) for r in rows]


async def mark_notification_read(
    notification_id: uuid.UUID, *, principal: AuthPrincipal
) -> NotificationResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        row = (
            await db.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.recipient_user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError(
                code="notification_not_found",
                title="Notification Not Found",
                detail="Notification not found in your inbox.",
                status_code=404,
            )
        row.is_read = True
        row.read_at = datetime.now(UTC)
        await db.flush()
        return NotificationResponse.model_validate(row)
