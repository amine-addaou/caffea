"""Phase 9 controlled idempotent automation engine & recipient-authorized owner notifications."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import AuthPrincipal
from app.core.config import get_settings
from app.core.errors import AppError, ForbiddenError
from app.database.session import db_session, tenant_scoped_session
from app.integrations import telegram_bot, whatsapp_cloud
from app.models.automation import (
    AutomationExecution,
    AutomationWorkflow,
    Notification,
    NotificationPreference,
)
from app.models.identity import User
from app.models.tenant import Branch, Organization, OrganizationMembership, Role, RolePermission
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
DEFAULT_BRIEFING_TIME = time(8)
DIGEST_PENDING = "pending_digest"
HIDDEN_NOTIFICATION_STATUSES = (
    DIGEST_PENDING,
    "included_in_digest",
    "suppressed_digest",
    "suppressed_opted_out",
    "suppressed_severity",
    "suppressed_category",
    "suppressed_quiet_hours",
    "suppressed_whatsapp_consent",
    "suppressed_whatsapp_template",
    "suppressed_whatsapp_recipient",
    "suppressed_telegram_consent",
)
ANOMALY_PREFERENCE_CATEGORIES = {
    "sales_drop": "sales",
    "waste_spike": "inventory",
    "supplier_price_increase": "procurement",
    "recurring_breakdown": "equipment",
}
DIGEST_COPY = {
    "fr": ("Récapitulatif des alertes ({count})", "Et {count} autres alertes."),
    "en": ("Alert digest ({count})", "And {count} more alerts."),
    "ar": ("ملخص التنبيهات ({count})", "و{count} تنبيهات أخرى."),
    "ary": ("ملخص التنبيهات ({count})", "و{count} تنبيهات خرين."),
}
logger = logging.getLogger(__name__)


def _organization_timezone(tz_name: str, organization_id: uuid.UUID) -> tzinfo:
    try:
        return ZoneInfo(tz_name)
    except (ValueError, ZoneInfoNotFoundError):
        logger.warning(
            "Invalid automation timezone for organization %s; using UTC", organization_id
        )
        return UTC


def _in_quiet_hours(now_local: datetime, start_hhmm: str | None, end_hhmm: str | None) -> bool:
    if not start_hhmm or not end_hhmm:
        return False
    cur = now_local.strftime("%H:%M")
    if start_hhmm <= end_hhmm:
        return start_hhmm <= cur < end_hhmm
    # Overnight window (e.g. 22:00 -> 07:00)
    return cur >= start_hhmm or cur < end_hhmm


def _noncritical_suppression(
    pref: NotificationPreference, *, category: str, severity: str
) -> str | None:
    if severity == "critical":
        return None
    if pref.opted_out:
        return "suppressed_opted_out"
    if SEVERITY_RANK.get(severity, 1) < SEVERITY_RANK.get(pref.min_severity, 1):
        return "suppressed_severity"
    if ANOMALY_PREFERENCE_CATEGORIES.get(category, category) not in pref.categories:
        return "suppressed_category"
    return None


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
    whatsapp_template: whatsapp_cloud.TemplateKind | None = None,
) -> Notification:
    """Enforce recipient authorization, quiet hours, severity, opt-out & honest delivery."""
    if is_confidential and not await _recipient_authorized_for_confidential(
        db, recipient_user_id=recipient_user_id
    ):
        raise ForbiddenError(
            "Confidential notifications can only be sent to authorized owners/finance roles."
        )

    pref = await _get_or_create_pref(db, organization_id=organization_id, user_id=recipient_user_id)
    title_text = title if isinstance(title, str) else title.get(pref.language, title["en"])
    body_text = body if isinstance(body, str) else body.get(pref.language, body["en"])
    title_text = title_text.strip()[:180]
    body_text = body_text.strip()[:2000]
    now = datetime.now(UTC)
    delivery_status = _noncritical_suppression(pref, category=category, severity=severity)
    if delivery_status is None and severity != "critical":
        if pref.frequency in {"hourly_digest", "daily_digest"}:
            delivery_status = DIGEST_PENDING
        elif pref.quiet_hours_start and pref.quiet_hours_end:
            tz_name = (
                await db.execute(
                    select(Organization.timezone).where(Organization.id == organization_id)
                )
            ).scalar_one()
            local_now = now.astimezone(_organization_timezone(tz_name, organization_id))
            if _in_quiet_hours(local_now, pref.quiet_hours_start, pref.quiet_hours_end):
                delivery_status = "suppressed_quiet_hours"

    if delivery_status is None and channel == "email":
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
    elif delivery_status is None and channel == "telegram":
        if not telegram_bot.is_configured(get_settings()):
            delivery_status = "queued_external_unconfigured"
        elif pref.opted_out or not pref.telegram_linked:
            delivery_status = "suppressed_telegram_consent"
        elif whatsapp_template is None:
            delivery_status = "suppressed_whatsapp_template"
        else:
            delivery_status = "telegram_pending"
    elif delivery_status is None and channel == "whatsapp_business":
        settings = get_settings()
        if not whatsapp_cloud.is_configured(settings):
            delivery_status = "queued_external_unconfigured"
        elif pref.opted_out or not pref.whatsapp_opted_in:
            delivery_status = "suppressed_whatsapp_consent"
        elif whatsapp_template is None or not whatsapp_cloud.template_name(
            settings, whatsapp_template
        ):
            delivery_status = "suppressed_whatsapp_template"
        else:
            delivery_status = "whatsapp_pending"
    elif delivery_status is None and channel != "in_app":
        delivery_status = "queued_external_unconfigured"

    notif = Notification(
        organization_id=organization_id,
        branch_id=branch_id,
        recipient_user_id=recipient_user_id,
        category=category,
        severity=severity,
        channel=channel,
        delivery_status=delivery_status or "delivered",
        whatsapp_template=whatsapp_template,
        title=title_text,
        body=body_text,
        locale=pref.language,
        is_confidential=is_confidential,
        resource_route=resource_route,
    )
    db.add(notif)
    await db.flush()
    return notif


def _whatsapp_workflow_template(
    workflow: AutomationWorkflow, severity: str
) -> whatsapp_cloud.TemplateKind | None:
    configured = workflow.action_config.get(
        "telegram_template", workflow.action_config.get("whatsapp_template")
    )
    if (
        workflow.trigger_type == "low_inventory"
        and severity == "critical"
        and configured == "critical_stock"
    ):
        return "critical_stock"
    return None


def _branch_for_notification(
    workflow: AutomationWorkflow, trigger_payload: dict[str, Any]
) -> uuid.UUID | None:
    branch = trigger_payload.get("branch_id")
    if workflow.branch_id is None and isinstance(branch, str):
        with suppress(ValueError):
            return uuid.UUID(branch)
    return workflow.branch_id


def _can_receive_whatsapp_branch(
    membership: OrganizationMembership, branch_id: uuid.UUID | None
) -> bool:
    return membership.all_branches or (
        branch_id is not None
        and any(scope.branch_id == branch_id for scope in membership.branch_scopes)
    )


async def _queue_whatsapp_purchase_approval(
    db: AsyncSession, *, workflow: AutomationWorkflow, execution: AutomationExecution
) -> None:
    if (
        workflow.trigger_type != "low_inventory"
        or workflow.action_type not in APPROVAL_MANDATORY_ACTIONS
        or workflow.action_config.get("channel") not in {"whatsapp_business", "telegram"}
        or workflow.action_config.get(
            "telegram_template", workflow.action_config.get("whatsapp_template")
        )
        != "purchase_approval"
    ):
        return
    options = {"channel": "telegram"} if workflow.action_config.get("channel") == "telegram" else {}
    await _queue_whatsapp_owner_template(
        db,
        organization_id=execution.organization_id,
        branch_id=execution.branch_id,
        kind="purchase_approval",
        **options,
    )


async def _queue_whatsapp_owner_template(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    kind: whatsapp_cloud.TemplateKind,
    channel: str = "whatsapp_business",
) -> None:
    settings = get_settings()
    if telegram_bot.is_configured(settings):
        channel = "telegram"
    elif channel == "telegram" or not whatsapp_cloud.is_configured(settings):
        return
    daily = kind == "daily_report"
    owners = (
        await db.scalars(
            select(OrganizationMembership)
            .join(Role, Role.id == OrganizationMembership.role_id)
            .options(selectinload(OrganizationMembership.branch_scopes))
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.status == "active",
                Role.slug == "owner",
            )
        )
    ).all()
    for owner in owners:
        if not _can_receive_whatsapp_branch(owner, branch_id):
            continue
        await create_notification_row(
            db,
            organization_id=organization_id,
            recipient_user_id=owner.user_id,
            branch_id=branch_id,
            category="reports" if daily else "procurement",
            severity="info" if daily else "warning",
            channel=channel,
            title="Rapport quotidien disponible" if daily else "Achat en attente d'approbation",
            body=(
                "Retrouvez le rapport dans CAFFÉA."
                if daily
                else "Consultez la demande dans CAFFÉA."
            ),
            is_confidential=False,
            resource_route="/analytics" if daily else "/automations",
            whatsapp_template=kind,
        )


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
        channel = str(cfg.get("channel", "in_app"))
        if channel == "whatsapp_business" and telegram_bot.is_configured(get_settings()):
            channel = "telegram"
        if workflow.action_type == "request_approval" and channel in {
            "whatsapp_business",
            "telegram",
        }:
            # The pending-approval transition owns the WhatsApp notice.
            channel = "in_app"
        branch_id = _branch_for_notification(workflow, trigger_payload)
        stmt = (
            select(OrganizationMembership)
            .options(selectinload(OrganizationMembership.role))
            .where(
                OrganizationMembership.organization_id == principal.organization_id,
                OrganizationMembership.status == "active",
            )
        )
        employee_action = workflow.trigger_type == "employee_action"
        external_chat = channel in {"whatsapp_business", "telegram"}
        if employee_action or external_chat:
            stmt = stmt.options(selectinload(OrganizationMembership.branch_scopes))
        members = (await db.execute(stmt)).scalars().all()
        if employee_action:
            branch_id = trigger_payload.get("branch_id")
            actor_user_id = trigger_payload.get("actor_user_id", str(principal.user_id))
            owner_ids = [
                member.user_id
                for member in members
                if member.role.slug == "owner"
                and str(member.user_id) != actor_user_id
                and (
                    member.all_branches
                    or any(str(scope.branch_id) == branch_id for scope in member.branch_scopes)
                )
            ]
        else:
            owner_ids = [
                m.user_id for m in members if m.role.slug in ("owner", "general_manager")
            ] or [principal.user_id]
        if external_chat:
            allowed_ids = {
                m.user_id
                for m in members
                if m.role.slug in ("owner", "general_manager")
                and _can_receive_whatsapp_branch(m, branch_id)
            }
            owner_ids = [user_id for user_id in owner_ids if user_id in allowed_ids]
        created_ids: list[str] = []
        delivery_failed = False
        severity = str(cfg.get("severity", trigger_payload.get("severity", "warning")))
        title = str(cfg.get("title", f"Automation: {workflow.name}"))
        if (
            workflow.trigger_type == "new_order"
            and trigger_payload.get("source") == "staff_pos"
            and title == "Nouvelle commande QR reçue"
        ):
            title = "Nouvelle commande au comptoir"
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
                branch_id=branch_id if external_chat else workflow.branch_id,
                category=str(cfg.get("category", "automation")),
                severity=severity,
                channel=channel,
                title=title,
                body=body,
                is_confidential=bool(cfg.get("is_confidential", False)),
                resource_route=str(cfg.get("resource_route", "/automations")),
                whatsapp_template=(
                    _whatsapp_workflow_template(workflow, severity) if external_chat else None
                ),
            )
            created_ids.append(str(row.id))
            delivery_failed |= row.delivery_status == "failed"
        result: dict[str, Any] = {"action": workflow.action_type, "notification_ids": created_ids}
        if delivery_failed:
            result["delivery_failed"] = True
        return result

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
        report_date = None
        scheduled_date = trigger_payload.get("date")
        if workflow.trigger_type == "scheduled" and isinstance(scheduled_date, str):
            with suppress(ValueError):
                report_date = date.fromisoformat(scheduled_date)
        rep = await analytics_service.generate_and_persist_report(
            BusinessReportCreateRequest(
                report_type="operational_summary",
                title=str(cfg.get("report_title", f"Automated Report: {workflow.name}"))[:180],
                period_preset="custom" if report_date is not None else "today",
                start_date=report_date,
                end_date=report_date,
                branch_id=workflow.branch_id,
            ),
            principal=principal,
            session=db,
        )
        if (
            workflow.trigger_type == "scheduled"
            and cfg.get("channel") in {"whatsapp_business", "telegram"}
            and cfg.get("telegram_template", cfg.get("whatsapp_template")) == "daily_report"
        ):
            options = {"channel": "telegram"} if cfg.get("channel") == "telegram" else {}
            await _queue_whatsapp_owner_template(
                db,
                organization_id=principal.organization_id,
                branch_id=workflow.branch_id,
                kind="daily_report",
                **options,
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
            await _queue_whatsapp_purchase_approval(db, workflow=wf, execution=exec_row)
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
        stmt = (
            select(AutomationExecution, AutomationWorkflow)
            .join(AutomationWorkflow, AutomationWorkflow.id == AutomationExecution.workflow_id)
            .order_by(AutomationExecution.created_at.desc())
        )
        if workflow_id is not None:
            stmt = stmt.where(AutomationExecution.workflow_id == workflow_id)
        rows = (await db.execute(stmt.limit(80))).all()
        return [_execution_response(execution, workflow, principal) for execution, workflow in rows]


def _retry_block_reason(
    execution: AutomationExecution, workflow: AutomationWorkflow, principal: AuthPrincipal
) -> str | None:
    if not principal.all_branches and (
        workflow.branch_id not in principal.allowed_branch_ids
        or (
            execution.branch_id is not None
            and execution.branch_id not in principal.allowed_branch_ids
        )
    ):
        return "outside_branch"
    if execution.status != "failed" or execution.mode != "live":
        return "not_failed"
    if workflow.status != "active":
        return "workflow_inactive"
    if execution.action_result.get("retryable") is not True or not _allows_automatic_retry(
        workflow
    ):
        return "unsafe_action"
    return None


def _execution_response(
    execution: AutomationExecution, workflow: AutomationWorkflow, principal: AuthPrincipal
) -> WorkflowExecutionResponse:
    response = WorkflowExecutionResponse.model_validate(execution)
    if execution.status == "failed":
        response.retry_block_reason = _retry_block_reason(execution, workflow, principal)
    return response


async def retry_execution(
    execution_id: uuid.UUID, *, expected_attempt_count: int, principal: AuthPrincipal
) -> WorkflowExecutionResponse:
    assert principal.organization_id is not None
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        row = (
            await db.execute(
                select(AutomationExecution, AutomationWorkflow)
                .join(AutomationWorkflow, AutomationWorkflow.id == AutomationExecution.workflow_id)
                .where(
                    AutomationExecution.organization_id == principal.organization_id,
                    AutomationExecution.id == execution_id,
                )
                .with_for_update(of=AutomationExecution)
            )
        ).one_or_none()
        if row is None:
            raise AppError(
                code="execution_not_found",
                title="Execution Not Found",
                detail="Automation execution does not exist in your organization.",
                status_code=404,
            )
        execution, workflow = row
        blocked = _retry_block_reason(execution, workflow, principal)
        if blocked == "outside_branch":
            raise ForbiddenError("You cannot retry this execution for its branch.")
        if blocked is not None or execution.attempt_count != expected_attempt_count:
            detail = {
                "not_failed": "Only failed live executions can be retried.",
                "workflow_inactive": "Activate the workflow before retrying.",
                "unsafe_action": "The previous action cannot be safely replayed.",
            }.get(blocked or "", "Another attempt has already started. Refresh the execution.")
            raise AppError(
                code="execution_retry_conflict",
                title="Execution Cannot Be Retried",
                detail=detail,
                status_code=409,
            )
        already_alerted = execution.action_result.get("failure_alerted") is True
        execution.attempt_count += 1
        await _attempt_automated_execution(
            db, execution=execution, workflow=workflow, principal=principal, now=datetime.now(UTC)
        )
        if already_alerted and execution.status == "failed":
            execution.action_result = {**execution.action_result, "failure_alerted": True}
        await record_audit_event(
            db,
            action="automation.execution_retried",
            resource_type="automation_execution",
            resource_id=str(execution.id),
            organization_id=principal.organization_id,
            branch_id=execution.branch_id,
            actor_user_id=principal.user_id,
            details={"attempt_count": execution.attempt_count, "status": execution.status},
        )
        return _execution_response(execution, workflow, principal)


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
        response = NotificationPreferenceResponse.model_validate(pref)
        if response.whatsapp_opted_in:
            phone = await db.scalar(select(User.phone_number).where(User.id == principal.user_id))
            response.whatsapp_opted_in = (
                whatsapp_cloud.normalized_phone(phone) == pref.whatsapp_opt_in_phone
            )
        return response


async def update_my_notification_preferences(
    payload: NotificationPreferenceUpdateRequest, *, principal: AuthPrincipal
) -> NotificationPreferenceResponse:
    assert principal.organization_id is not None
    updates = payload.model_dump(exclude_unset=True)
    whatsapp_consent = updates.pop("whatsapp_opt_in", None)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        pref = await _get_or_create_pref(
            db, organization_id=principal.organization_id, user_id=principal.user_id
        )
        for k, v in updates.items():
            if k == "channels" and v is None:
                continue
            setattr(pref, k, v)
        if whatsapp_consent is True:
            phone = await db.scalar(
                select(User.phone_number).where(
                    User.id == principal.user_id, User.is_active.is_(True)
                )
            )
            normalized = whatsapp_cloud.normalized_phone(phone)
            if normalized is None:
                raise AppError(
                    code="whatsapp_phone_required",
                    title="WhatsApp Phone Required",
                    detail="Set your account phone number in international +country code format.",
                    status_code=422,
                )
            pref.whatsapp_opt_in_phone = normalized
            pref.channels = {**pref.channels, "whatsapp_business": True}
        elif whatsapp_consent is False or pref.channels.get("whatsapp_business") is not True:
            pref.whatsapp_opt_in_phone = None
            if whatsapp_consent is False:
                pref.channels = {**pref.channels, "whatsapp_business": False}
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
                    .where(
                        Notification.recipient_user_id == principal.user_id,
                        Notification.delivery_status.not_in(HIDDEN_NOTIFICATION_STATUSES),
                    )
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
                    Notification.delivery_status.not_in(HIDDEN_NOTIFICATION_STATUSES),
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
            "action_config": {
                "report_title": "Briefing Quotidien Automatique 24/7",
                "local_time": "08:00",
            },
            "requires_approval": False,
        },
        {
            "name": "Suivi des actions sur les employés",
            "description": "Alerte les autres propriétaires autorisés du café.",
            "trigger_type": "employee_action",
            "conditions": {},
            "action_type": "notify_owner",
            "action_config": {
                "category": "automation",
                "severity": "warning",
                "channel": "in_app",
                "title": "Accès employé modifié",
                "resource_route": "/employees",
            },
            "requires_approval": False,
        },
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
    existing_names = set((await db.execute(select(AutomationWorkflow.name))).scalars().all())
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


def _automation_principal(organization_id: uuid.UUID, user_id: uuid.UUID) -> AuthPrincipal:
    return AuthPrincipal(
        user_id=user_id,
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


def _briefing_time(workflow: AutomationWorkflow) -> time:
    value = workflow.action_config.get("local_time")
    if isinstance(value, str) and len(value) == 5 and value[2] == ":":
        try:
            return time.fromisoformat(value)
        except ValueError:
            pass
    return DEFAULT_BRIEFING_TIME


def _allows_automatic_retry(workflow: AutomationWorkflow) -> bool:
    """Only replay effects that are rolled back with the attempt's database savepoint."""
    if workflow.requires_approval:
        return False
    if workflow.action_type == "notify_owner":
        return str(workflow.action_config.get("channel", "in_app")) == "in_app"
    return workflow.action_type in {"create_task", "generate_report"}


async def _attempt_automated_execution(
    db: AsyncSession,
    *,
    execution: AutomationExecution,
    workflow: AutomationWorkflow,
    principal: AuthPrincipal,
    now: datetime,
) -> None:
    retryable = _allows_automatic_retry(workflow)
    try:
        async with db.begin_nested():
            result = await _execute_workflow_action(
                db,
                workflow=workflow,
                trigger_payload=execution.trigger_payload,
                principal=principal,
            )
    except Exception as exc:
        logger.warning("Automation execution %s failed (%s)", execution.id, type(exc).__name__)
        execution.error_message = f"Automation action failed ({type(exc).__name__})."
        result = {"retryable": retryable}
        if retryable:
            delay = timedelta(minutes=15 * 2 ** min(execution.attempt_count - 1, 4))
            result["retry_after"] = (now + delay).isoformat()
        execution.status = "failed"
    else:
        if result.get("delivery_failed"):
            execution.error_message = "External notification delivery could not be confirmed."
            result["retryable"] = False
            execution.status = "failed"
        else:
            execution.error_message = None
            execution.status = "completed"
    execution.action_result = result
    execution.completed_at = now


async def emit_business_event(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    trigger_type: str,
    idempotency_key: str,
    trigger_payload: dict[str, Any],
    branch_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    scheduled_local_time: time | None = None,
) -> int:
    """Evaluate & execute matching active workflows inside the active tenant RLS transaction."""
    workflows = (
        (
            await db.execute(
                select(AutomationWorkflow)
                .where(
                    AutomationWorkflow.organization_id == organization_id,
                    AutomationWorkflow.trigger_type == trigger_type,
                    AutomationWorkflow.status == "active",
                )
                .order_by(AutomationWorkflow.id)
                .with_for_update()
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

    system_principal = _automation_principal(organization_id, resolved_user_id)

    now = datetime.now(UTC)
    payload_with_branch = dict(trigger_payload)
    if branch_id is not None and "branch_id" not in payload_with_branch:
        payload_with_branch["branch_id"] = str(branch_id)
    if trigger_type == "employee_action" and actor_user_id is not None:
        payload_with_branch["actor_user_id"] = str(actor_user_id)

    executed = 0
    for wf in workflows:
        if scheduled_local_time is not None and scheduled_local_time < _briefing_time(wf):
            continue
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
            execution = AutomationExecution(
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
            db.add(execution)
            await _queue_whatsapp_purchase_approval(db, workflow=wf, execution=execution)
            executed += 1
            continue

        execution = AutomationExecution(
            organization_id=organization_id,
            branch_id=branch_id or wf.branch_id,
            workflow_id=wf.id,
            idempotency_key=wf_idem_key,
            mode="live",
            status="failed",
            trigger_payload=payload_with_branch,
            conditions_matched=True,
            triggered_by_user_id=resolved_user_id,
        )
        db.add(execution)
        await db.flush()
        await _attempt_automated_execution(
            db,
            execution=execution,
            workflow=wf,
            principal=system_principal,
            now=now,
        )
        executed += 1

    if executed:
        await db.flush()
    return executed


async def _process_failed_executions(
    db: AsyncSession, *, organization_id: uuid.UUID, owner_user_id: uuid.UUID, now: datetime
) -> tuple[int, int]:
    result = AutomationExecution.action_result
    retry_after = result["retry_after"].as_string()
    rows = (
        await db.execute(
            select(AutomationExecution, AutomationWorkflow)
            .join(AutomationWorkflow, AutomationWorkflow.id == AutomationExecution.workflow_id)
            .where(
                AutomationExecution.organization_id == organization_id,
                AutomationExecution.status == "failed",
                AutomationExecution.mode == "live",
                AutomationWorkflow.status == "active",
                result["failure_alerted"].as_boolean().is_not(True),
                or_(
                    retry_after.is_(None),
                    retry_after <= now.isoformat(),
                    AutomationExecution.attempt_count > AutomationWorkflow.max_retries,
                ),
            )
            .order_by(
                func.coalesce(AutomationExecution.completed_at, AutomationExecution.created_at)
            )
            .limit(50)
            .with_for_update(of=AutomationExecution, skip_locked=True)
        )
    ).all()
    principal = _automation_principal(organization_id, owner_user_id)
    retried = alerted = 0
    for execution, workflow in rows:
        if (
            execution.action_result.get("retryable") is True
            and _allows_automatic_retry(workflow)
            and execution.attempt_count <= workflow.max_retries
        ):
            execution.attempt_count += 1
            await _attempt_automated_execution(
                db, execution=execution, workflow=workflow, principal=principal, now=now
            )
            retried += 1

        if execution.status != "failed":
            continue
        if (
            execution.action_result.get("retryable") is True
            and _allows_automatic_retry(workflow)
            and execution.attempt_count <= workflow.max_retries
        ):
            continue
        await create_notification_row(
            db,
            organization_id=organization_id,
            recipient_user_id=owner_user_id,
            branch_id=execution.branch_id,
            category="automation",
            severity="critical",
            channel="in_app",
            title="Échec définitif d'une automatisation",
            body=f"Consultez l'exécution {execution.id} dans les automatisations.",
            is_confidential=False,
            resource_route="/automations",
        )
        execution.action_result = {**execution.action_result, "failure_alerted": True}
        alerted += 1
    return retried, alerted


async def _deliver_notification_digests(
    db: AsyncSession, *, organization_id: uuid.UUID, local_now: datetime
) -> int:
    """Deliver one in-app digest per recipient and period, including any quiet-hours backlog."""
    hour_start = local_now.replace(minute=0, second=0, microsecond=0).astimezone(UTC)
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0, fold=0).astimezone(UTC)
    pending = (
        select(Notification.id)
        .where(
            Notification.organization_id == organization_id,
            Notification.recipient_user_id == NotificationPreference.user_id,
            Notification.delivery_status == DIGEST_PENDING,
            or_(
                (NotificationPreference.frequency == "daily_digest")
                & (Notification.created_at < day_start),
                (NotificationPreference.frequency != "daily_digest")
                & (Notification.created_at < hour_start),
            ),
        )
        .exists()
    )
    recipients = (
        await db.execute(
            select(NotificationPreference, OrganizationMembership)
            .join(
                OrganizationMembership,
                (OrganizationMembership.organization_id == NotificationPreference.organization_id)
                & (OrganizationMembership.user_id == NotificationPreference.user_id),
            )
            .options(selectinload(OrganizationMembership.branch_scopes))
            .where(
                NotificationPreference.organization_id == organization_id,
                OrganizationMembership.status == "active",
                pending,
            )
            .order_by(NotificationPreference.id)
            .with_for_update(of=NotificationPreference, skip_locked=True)
        )
    ).all()

    delivered = 0
    for pref, membership in recipients:
        if not pref.opted_out and _in_quiet_hours(
            local_now, pref.quiet_hours_start, pref.quiet_hours_end
        ):
            continue
        daily = pref.frequency == "daily_digest"
        cutoff = day_start if daily else hour_start
        period_key = (
            f"daily:{local_now.date().isoformat()}" if daily else f"hourly:{cutoff.isoformat()}"
        )
        digest_id = uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"caffea:notification-digest:{organization_id}:{pref.user_id}:{period_key}",
        )
        if await db.get(Notification, digest_id) is not None:
            continue
        queued = (
            await db.scalars(
                select(Notification)
                .where(
                    Notification.organization_id == organization_id,
                    Notification.recipient_user_id == pref.user_id,
                    Notification.delivery_status == DIGEST_PENDING,
                    Notification.created_at < cutoff,
                )
                .order_by(Notification.created_at, Notification.id)
            )
        ).all()
        branch_access = {scope.branch_id for scope in membership.branch_scopes}
        can_read_confidential = any(n.is_confidential for n in queued) and (
            await _recipient_authorized_for_confidential(db, recipient_user_id=pref.user_id)
        )
        included: list[Notification] = []
        for notification in queued:
            if (
                _noncritical_suppression(
                    pref, category=notification.category, severity=notification.severity
                )
                or (notification.is_confidential and not can_read_confidential)
                or (
                    notification.branch_id is not None
                    and not membership.all_branches
                    and notification.branch_id not in branch_access
                )
            ):
                notification.delivery_status = "suppressed_digest"
            else:
                notification.delivery_status = "included_in_digest"
                included.append(notification)

        if not included:
            continue
        title, remaining = DIGEST_COPY.get(pref.language, DIGEST_COPY["fr"])
        lines = [f"• {n.title}\n{n.body.strip()[:110]}" for n in included[:6]]
        if len(included) > len(lines):
            lines.append(remaining.format(count=len(included) - len(lines)))
        db.add(
            Notification(
                id=digest_id,
                organization_id=organization_id,
                recipient_user_id=pref.user_id,
                category="automation",
                severity=max((n.severity for n in included), key=lambda s: SEVERITY_RANK.get(s, 1)),
                channel="in_app",
                delivery_status="delivered",
                title=title.format(count=len(included)),
                body="\n".join(lines),
                locale=pref.language,
                is_confidential=any(n.is_confidential for n in included),
            )
        )
        delivered += 1
    await db.flush()
    return delivered


async def run_scheduled_automation_tick() -> dict[str, Any]:
    """24/7 multi-tenant autonomous tick executed by Vercel Schedules / external Cron.

    Discovers active organizations via SECURITY DEFINER helper, then processes each
    tenant inside its own strict PostgreSQL FORCE RLS transaction.
    """
    # The scanner uses this module's notification delivery and preference rules.
    from app.ai.anomalies import scan_organization
    from app.services.cafe_hours import get_cafe_hours_status
    from app.services.daily_report_service import send_daily_report_for_org
    from app.services.whatsapp_delivery_service import dispatch_queued_whatsapp

    settings = get_settings()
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
        "retried_executions": 0,
        "failure_alerts": 0,
        "notification_digests": 0,
        "daily_reports_emailed": 0,
        "whatsapp_attempts": 0,
        "telegram_attempts": 0,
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
            timezone = _organization_timezone(tz_name, org_id)
            local_now = now.astimezone(timezone)
            local_date = local_now.date().isoformat()
            sched_count = await emit_business_event(
                db,
                organization_id=org_id,
                trigger_type="scheduled",
                idempotency_key=f"daily:{local_date}",
                trigger_payload={"date": local_date, "timezone": str(timezone), "severity": "info"},
                actor_user_id=owner_user_id,
                scheduled_local_time=local_now.time(),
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

            retried, alerted = await _process_failed_executions(
                db, organization_id=org_id, owner_user_id=owner_user_id, now=now
            )
            summary["retried_executions"] += retried
            summary["failure_alerts"] += alerted
            summary["notification_digests"] += await _deliver_notification_digests(
                db, organization_id=org_id, local_now=local_now
            )

            # 4. Automatic End-of-Day Detailed Email Report at Cafe Closing Time (1x/day idempotent)
            org_row = (
                await db.execute(select(Organization).where(Organization.id == org_id))
            ).scalar_one_or_none()
            if isinstance(org_row, Organization):
                prefs = (
                    org_row.business_preferences
                    if isinstance(org_row.business_preferences, dict)
                    else {}
                )
                hours_st = get_cafe_hours_status(org_row.opening_hours, org_row.timezone, now)
                if (
                    bool(prefs.get("daily_report_enabled", True))
                    and hours_st.past_closing_time
                    and prefs.get("daily_digest_last_sent_date") != local_date
                ):
                    owner_user = (
                        await db.execute(select(User).where(User.id == owner_user_id))
                    ).scalar_one_or_none()
                    recipient = str(
                        prefs.get("daily_report_email")
                        or (owner_user.email if owner_user else "")
                    ).strip()
                    if recipient:
                        try:
                            await send_daily_report_for_org(
                                db,
                                org_row,
                                recipient_email=recipient,
                                actor_user_id=owner_user_id,
                                settings=settings,
                                report_date=local_now.date(),
                                trigger_source="closing_time_cron",
                            )
                            summary["daily_reports_emailed"] += 1
                        except Exception:
                            logger.warning(
                                "daily_report_cron_failed",
                                extra={"organization_id": str(org_id)},
                            )

        if telegram_bot.is_configured(settings):
            summary["telegram_attempts"] += await dispatch_queued_whatsapp(
                settings,
                organization_id=org_id,
                owner_id=owner_user_id,
                local_now=local_now,
                channel="telegram",
            )
        elif whatsapp_cloud.is_configured(settings):
            summary["whatsapp_attempts"] += await dispatch_queued_whatsapp(
                settings, organization_id=org_id, owner_id=owner_user_id, local_now=local_now
            )

    return summary
