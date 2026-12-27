"""Phase 9 controlled idempotent automation engine & recipient-authorized owner notifications."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfoNotFoundError

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError
from app.database.session import db_session, tenant_scoped_session
from app.models.automation import (
    AutomationExecution,
    AutomationWorkflow,
    Notification,
    NotificationPreference,
)
from app.models.identity import User
from app.models.tenant import Branch, OrganizationMembership, Role, RolePermission
from app.models.vision import CameraDevice
from app.models.workforce_equipment import EquipmentAsset, WorkforceTask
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
from app.services.email_service import resolve_email_provider, send_notification_email

SEVERITY_RANK: dict[str, int] = {"info": 1, "warning": 2, "critical": 3}
APPROVAL_MANDATORY_ACTIONS: frozenset[str] = frozenset({"draft_purchase_order", "request_approval"})
logger = logging.getLogger(__name__)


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
    title_text = (title if isinstance(title, str) else title.get(pref.language, title["en"]))
    body_text = (body if isinstance(body, str) else body.get(pref.language, body["en"]))
    title_text = title_text.strip()[:180]
    body_text = body_text.strip()[:2000]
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
    elif channel == "email":
        settings = get_settings()
        if resolve_email_provider(settings) == "disabled":
            delivery_status = "queued_external_unconfigured"
        else:
            recipient = (
                await db.execute(select(User).where(User.id == recipient_user_id))
            ).scalar_one_or_none()
            if recipient is not None and recipient.email:
                email_res = await send_notification_email(
                    settings=settings,
                    to_email=recipient.email,
                    full_name=recipient.full_name,
                    title=title_text,
                    body=body_text,
                    severity=severity,
                    locale=pref.language,
                )
                delivery_status = "delivered" if email_res == "sent" else "failed"
            else:
                delivery_status = "failed"
    elif channel != "in_app":
        # External channels (WhatsApp Business Cloud API, SMS, push) require approved
        # external provider credentials and must never pretend live external delivery without them.
        delivery_status = "queued_external_unconfigured"

    notif = Notification(
        organization_id=organization_id,
        branch_id=branch_id,
        recipient_user_id=recipient_user_id,
        category=category,
        severity=severity,
        channel=channel,
        delivery_status=delivery_status,
        title=title_text,
        body=body_text,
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


# ---------------------------------------------------------------------------
# Architecture-Aware Provisioning, Real-Time Hooks & 24/7 Autonomous Scheduler
# ---------------------------------------------------------------------------


def _build_architecture_workflow_blueprints(
    enabled_modules: dict[str, bool],
    equipment_profile: dict[str, str],
) -> list[dict[str, Any]]:
    """Derive tailored 24/7 workflows matching the café's declared hardware & modules."""
    if not enabled_modules.get("automation_engine", True):
        return []

    blueprints: list[dict[str, Any]] = [
        {
            "name": "Briefing & Rapport Quotidien 24/7",
            "description": (
                "Génère automatiquement un résumé opérationnel quotidien basé sur "
                "les données vérifiées de votre café."
            ),
            "trigger_type": "scheduled",
            "conditions": {},
            "action_type": "generate_report",
            "action_config": {"report_title": "Briefing Quotidien Automatique 24/7"},
            "requires_approval": False,
        }
    ]

    if enabled_modules.get("inventory", True):
        blueprints.append(
            {
                "name": "Alerte Stock Bas & Brouillon Réassort",
                "description": (
                    "Détecte automatiquement les ruptures imminentes et prépare une "
                    "proposition de commande soumise à votre approbation."
                ),
                "trigger_type": "low_inventory",
                "conditions": {},
                "action_type": "draft_purchase_order",
                "action_config": {"category": "inventory", "severity": "warning"},
                "requires_approval": True,
            }
        )

    if enabled_modules.get("qr_ordering", True):
        blueprints.append(
            {
                "name": "Suivi Temps Réel Commandes QR",
                "description": (
                    "Notifie l'équipe dès qu'une commande client est passée via le menu QR."
                ),
                "trigger_type": "new_order",
                "conditions": {"min_amount": 0},
                "action_type": "notify_owner",
                "action_config": {
                    "category": "sales",
                    "severity": "info",
                    "channel": "in_app",
                    "title": "Nouvelle commande QR reçue",
                    "resource_route": "/operations",
                },
                "requires_approval": False,
            }
        )

    if enabled_modules.get("reservations", True):
        blueprints.append(
            {
                "name": "Suivi Nouvelles Réservations",
                "description": "Alerte automatique lors de chaque nouvelle réservation de table.",
                "trigger_type": "new_reservation",
                "conditions": {},
                "action_type": "notify_owner",
                "action_config": {
                    "category": "sales",
                    "severity": "info",
                    "channel": "in_app",
                    "title": "Nouvelle réservation enregistrée",
                    "resource_route": "/operations",
                },
                "requires_approval": False,
            }
        )

    if (
        enabled_modules.get("equipment_maintenance", True)
        or equipment_profile.get("coffee_machines", "none") != "none"
        or equipment_profile.get("refrigerator_sensors", "none") != "none"
    ):
        blueprints.append(
            {
                "name": "Maintenance Préventive & Équipements 24/7",
                "description": (
                    "Crée automatiquement une tâche dès qu'un équipement atteint son "
                    "échéance de maintenance préventive."
                ),
                "trigger_type": "maintenance_due",
                "conditions": {},
                "action_type": "create_task",
                "action_config": {
                    "task_title": "[Auto 24/7] Contrôle maintenance équipement",
                    "task_category": "maintenance",
                    "task_priority": "high",
                },
                "requires_approval": False,
            }
        )

    if enabled_modules.get("pos_connector", False):
        blueprints.append(
            {
                "name": "Surveillance Synchronisation Caisse (POS)",
                "description": (
                    "Signale les événements ou écarts détectés sur votre caisse connectée."
                ),
                "trigger_type": "pos_event",
                "conditions": {},
                "action_type": "notify_owner",
                "action_config": {
                    "category": "sales",
                    "severity": "warning",
                    "channel": "in_app",
                    "title": "Événement POS à vérifier",
                    "resource_route": "/analytics",
                },
                "requires_approval": False,
            }
        )

    if enabled_modules.get("smart_vision", False) and (
        equipment_profile.get("cameras", "none") != "none"
    ):
        blueprints.append(
            {
                "name": "Smart Vision 24/7 — Revue Humaine & Caméras",
                "description": (
                    "Crée une demande de vérification humaine lors d'un écart Smart Till "
                    "Check, d'une file d'attente élevée ou d'une caméra hors-ligne."
                ),
                "trigger_type": "unusual_activity",
                "conditions": {},
                "action_type": "request_approval",
                "action_config": {
                    "category": "automation",
                    "severity": "warning",
                    "channel": "in_app",
                    "title": "Alerte Smart Vision — Revue humaine requise",
                    "resource_route": "/vision",
                },
                "requires_approval": True,
            }
        )

    return blueprints


async def provision_architecture_workflows(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    enabled_modules: dict[str, bool],
    equipment_profile: dict[str, str],
    actor_user_id: uuid.UUID,
) -> int:
    """Idempotently create tailored 24/7 workflows aligned with the café's equipment & modules."""
    existing_names = set(
        (await db.execute(select(AutomationWorkflow.name))).scalars().all()
    )
    blueprints = _build_architecture_workflow_blueprints(enabled_modules, equipment_profile)
    created = 0
    for bp in blueprints:
        name = str(bp["name"])
        if name in existing_names:
            continue
        wf = AutomationWorkflow(
            organization_id=organization_id,
            branch_id=None,
            name=name,
            description=str(bp["description"]),
            trigger_type=str(bp["trigger_type"]),
            conditions=dict(bp["conditions"]),
            action_type=str(bp["action_type"]),
            action_config=dict(bp["action_config"]),
            requires_approval=bool(bp["requires_approval"]),
            max_retries=2,
            status="active",
            created_by_user_id=actor_user_id,
        )
        db.add(wf)
        created += 1
    if created:
        await db.flush()
    return created


async def emit_business_event(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    trigger_type: str,
    idempotency_key: str,
    trigger_payload: dict[str, Any],
    branch_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> int:
    """Evaluate & execute matching active workflows inside the active tenant RLS transaction."""
    workflows = (
        (
            await db.execute(
                select(AutomationWorkflow).where(
                    AutomationWorkflow.trigger_type == trigger_type,
                    AutomationWorkflow.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    if not workflows:
        return 0

    # Resolve acting principal inside tenant scope (prefer caller or active org owner)
    resolved_user_id = actor_user_id
    if resolved_user_id is None:
        owner_member = (
            await db.execute(
                select(OrganizationMembership)
                .options(selectinload(OrganizationMembership.role))
                .where(OrganizationMembership.status == "active")
                .limit(1)
            )
        ).scalar_one_or_none()
        if owner_member is None:
            return 0
        resolved_user_id = owner_member.user_id

    system_principal = AuthPrincipal(
        user_id=resolved_user_id,
        session_id=uuid.uuid4(),
        email="scheduler@caffea.internal",
        full_name="CAFFÉA 24/7 Automation Engine",
        email_verified=True,
        mfa_enabled=False,
        step_up_active=False,
        organization_id=organization_id,
        membership_id=None,
        role_slug="owner",
        all_branches=True,
        allowed_branch_ids=frozenset(),
        permissions=frozenset(
            {
                "automation.manage",
                "reports.operational.read",
                "reports.financial.read",
                "org.read",
            }
        ),
        ip_address=None,
        user_agent="caffea-automation-engine/24x7",
    )

    now = datetime.now(UTC)
    payload_with_branch = dict(trigger_payload)
    if branch_id is not None and "branch_id" not in payload_with_branch:
        payload_with_branch["branch_id"] = str(branch_id)

    executed = 0
    for wf in workflows:
        wf_idem_key = f"{wf.id.hex[:12]}:{idempotency_key}"[:128]
        dup = (
            await db.execute(
                select(AutomationExecution.id).where(
                    AutomationExecution.idempotency_key == wf_idem_key
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            continue

        if not _evaluate_conditions(wf.conditions, payload_with_branch, wf.branch_id):
            continue

        wf.last_triggered_at = now
        if wf.requires_approval:
            db.add(
                AutomationExecution(
                    organization_id=organization_id,
                    branch_id=branch_id or wf.branch_id,
                    workflow_id=wf.id,
                    idempotency_key=wf_idem_key,
                    mode="live",
                    status="pending_approval",
                    trigger_payload=payload_with_branch,
                    conditions_matched=True,
                    action_result={"awaiting_owner_approval": True},
                    triggered_by_user_id=resolved_user_id,
                )
            )
            executed += 1
            continue

        result_data = await _execute_workflow_action(
            db,
            workflow=wf,
            trigger_payload=payload_with_branch,
            principal=system_principal,
        )
        db.add(
            AutomationExecution(
                organization_id=organization_id,
                branch_id=branch_id or wf.branch_id,
                workflow_id=wf.id,
                idempotency_key=wf_idem_key,
                mode="live",
                status="completed",
                trigger_payload=payload_with_branch,
                conditions_matched=True,
                action_result=result_data,
                triggered_by_user_id=resolved_user_id,
                completed_at=now,
            )
        )
        executed += 1

    if executed:
        await db.flush()
    return executed


async def run_scheduled_automation_tick() -> dict[str, Any]:
    """24/7 multi-tenant autonomous tick executed by Vercel Schedules / external Cron.

    Discovers active organizations via SECURITY DEFINER helper, then processes each
    tenant inside its own strict PostgreSQL FORCE RLS transaction.
    """
    # The scanner uses this module's notification delivery and preference rules.
    from app.ai.anomalies import scan_organization

    now = datetime.now(UTC)
    today_iso = now.date().isoformat()
    hour_bucket = now.strftime("%Y-%m-%dT%H")
    stale_cutoff = now - timedelta(minutes=15)

    async with db_session() as discovery_db:
        tenant_rows = (
            await discovery_db.execute(
                text(
                    "SELECT organization_id, owner_user_id, timezone "
                    "FROM public.list_active_automation_tenants()"
                )
            )
        ).all()

    summary: dict[str, Any] = {
        "ran_at": now.isoformat(),
        "tenants_scanned": len(tenant_rows),
        "scheduled_executions": 0,
        "maintenance_alerts": 0,
        "camera_offline_alerts": 0,
        "anomaly_scans": 0,
        "anomaly_scans_skipped": 0,
        "anomaly_scan_errors": 0,
        "anomaly_findings": 0,
        "anomaly_notifications": 0,
    }

    for org_id, owner_user_id, tz_name in tenant_rows:
        try:
            scan = await scan_organization(org_id, publish=True, now=now)
        except (SQLAlchemyError, ValueError, ZoneInfoNotFoundError) as exc:
            # The scan rolls back independently and will be retried on the next tick.
            summary["anomaly_scan_errors"] += 1
            logger.warning(
                "anomaly_scheduler_scan_failed",
                extra={"organization_id": str(org_id), "error_type": type(exc).__name__},
            )
        else:
            if scan.already_scanned:
                summary["anomaly_scans_skipped"] += 1
            else:
                summary["anomaly_scans"] += 1
                summary["anomaly_findings"] += scan.findings
                summary["anomaly_notifications"] += scan.notifications

        async with tenant_scoped_session(org_id, user_id=owner_user_id) as db:
            # 1. Daily scheduled briefings / reports (idempotent once per UTC day)
            sched_count = await emit_business_event(
                db,
                organization_id=org_id,
                trigger_type="scheduled",
                idempotency_key=f"daily:{today_iso}",
                trigger_payload={"date": today_iso, "timezone": str(tz_name), "severity": "info"},
                actor_user_id=owner_user_id,
            )
            summary["scheduled_executions"] += sched_count

            # 2. Overdue preventive maintenance checks (idempotent per asset per day)
            overdue_assets = (
                (
                    await db.execute(
                        select(EquipmentAsset).where(
                            EquipmentAsset.status != "retired",
                            EquipmentAsset.next_maintenance_due.is_not(None),
                            EquipmentAsset.next_maintenance_due <= now.date(),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for asset in overdue_assets:
                m_cnt = await emit_business_event(
                    db,
                    organization_id=org_id,
                    trigger_type="maintenance_due",
                    idempotency_key=f"maint:{asset.id.hex[:12]}:{today_iso}",
                    trigger_payload={
                        "equipment_id": str(asset.id),
                        "equipment_name": asset.name,
                        "due_date": str(asset.next_maintenance_due),
                        "severity": "warning",
                    },
                    branch_id=asset.branch_id,
                    actor_user_id=owner_user_id,
                )
                summary["maintenance_alerts"] += m_cnt

            # 3. Active Smart Vision camera 24/7 liveness watchdog (stale > 15 min)
            stale_cameras = (
                (
                    await db.execute(
                        select(CameraDevice).where(
                            CameraDevice.status == "active",
                            CameraDevice.last_heartbeat_at.is_not(None),
                            CameraDevice.last_heartbeat_at < stale_cutoff,
                        )
                    )
                )
                .scalars()
                .all()
            )
            for cam in stale_cameras:
                c_cnt = await emit_business_event(
                    db,
                    organization_id=org_id,
                    trigger_type="unusual_activity",
                    idempotency_key=f"cam_offline:{cam.id.hex[:12]}:{hour_bucket}",
                    trigger_payload={
                        "camera_id": str(cam.id),
                        "camera_name": cam.name,
                        "reason": "camera_heartbeat_stale",
                        "severity": "critical",
                    },
                    branch_id=cam.branch_id,
                    actor_user_id=owner_user_id,
                )
                summary["camera_offline_alerts"] += c_cnt

    return summary
