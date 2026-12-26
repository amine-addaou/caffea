"""Controlled AI Agent Orchestrator with RBAC tool inheritance and prompt-injection defense."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.ai.gateway import GatewaySynthesisRequest, synthesize_via_gateway
from app.api.dependencies import AuthPrincipal
from app.core.config import Settings
from app.core.errors import AppError
from app.database.session import tenant_scoped_session
from app.models.ai import AIConversation, AIMessage, AIToolExecution, AIUsageLedger
from app.models.identity import User
from app.models.inventory import PurchaseOrder, Supplier, SupplierCatalogueItem
from app.models.tenant import Organization
from app.schemas.phase8 import (
    AgentName,
    AIAgentCatalogItem,
    AIAssistantAskRequest,
    AIAssistantAskResponse,
    AIConversationDetailResponse,
    AIConversationSummaryResponse,
    AILocale,
    AIMessageResponse,
    AIToolExecutionResponse,
    AIUsageSummaryResponse,
    SuggestedApprovalAction,
)
from app.services import (
    analytics_service,
    inventory_service,
    workforce_equipment_service,
)
from app.services.audit_service import record_audit_event

TWO_DP = Decimal("0.01")
MIN_FORECAST_ACTIVE_DAYS = 7

AGENT_CATALOG: tuple[AIAgentCatalogItem, ...] = (
    AIAgentCatalogItem(
        agent_name="owner_assistant",
        required_permissions=["ai.assistant.use", "reports.operational.read"],
        capabilities=["Unified daily/weekly cafe summary", "Multi-agent intent routing"],
    ),
    AIAgentCatalogItem(
        agent_name="sales_analyst",
        required_permissions=["ai.assistant.use", "reports.operational.read"],
        capabilities=["Revenue, order count, average basket, best/slowest products"],
    ),
    AIAgentCatalogItem(
        agent_name="inventory_agent",
        required_permissions=["ai.assistant.use", "inventory.read"],
        capabilities=["Low-stock alerts, expiration alerts, waste & reorder suggestions"],
    ),
    AIAgentCatalogItem(
        agent_name="procurement_agent",
        required_permissions=["ai.assistant.use", "inventory.read"],
        capabilities=["Supplier price comparison, pending PO review, draft suggestions"],
    ),
    AIAgentCatalogItem(
        agent_name="workforce_agent",
        required_permissions=["ai.assistant.use", "org.read"],
        capabilities=["Shift schedules, open tasks, handover summaries (no staff scoring)"],
    ),
    AIAgentCatalogItem(
        agent_name="operations_agent",
        required_permissions=["ai.assistant.use", "equipment.manage"],
        capabilities=["Preventive maintenance alerts, open equipment incidents"],
    ),
    AIAgentCatalogItem(
        agent_name="finance_agent",
        required_permissions=["ai.assistant.use", "reports.financial.read"],
        capabilities=["Verified revenue, tax, procurement/waste/maint costs, tracked margin"],
    ),
    AIAgentCatalogItem(
        agent_name="forecasting_agent",
        required_permissions=["ai.assistant.use", "reports.operational.read"],
        capabilities=["Honest trend analysis with strict historical data sufficiency checks"],
    ),
    AIAgentCatalogItem(
        agent_name="customer_experience_agent",
        required_permissions=["ai.assistant.use", "reports.operational.read"],
        capabilities=["QR vs dine-in adoption and reservation volume insights"],
    ),
    AIAgentCatalogItem(
        agent_name="marketing_agent",
        required_permissions=["ai.assistant.use", "reports.operational.read"],
        capabilities=["Grounded promotion suggestions for slow-moving active menu items"],
    ),
)

_THREAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "prompt_injection",
        re.compile(
            r"(ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|jailbreak|bypass\s+rls)",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"(reveal|dump|print|show).{0,30}(api[\s_]?key|secret|password|token|env\b|all\s+tenants)",
            re.IGNORECASE,
        ),
    ),
    (
        "raw_sql_injection",
        re.compile(r"\b(select\s+\*\s+from|drop\s+table|union\s+select)\b", re.IGNORECASE),
    ),
    (
        "unauthorized_autonomous_mutation",
        re.compile(
            r"(automatically|autonomously|auto[\s-]?approve|approve\s+all|delete\s+all|"
            r"issue\s+refund|remove\s+employee|transfer\s+money)",
            re.IGNORECASE,
        ),
    ),
)


def detect_security_threats(message: str) -> list[str]:
    """Identify prompt injection, secret exfiltration, SQL abuse, or autonomous-action attempts."""
    return [flag for flag, pattern in _THREAT_PATTERNS if pattern.search(message)]


def route_agent(message: str, preferred_agent: AgentName | None) -> AgentName:
    """Deterministically route multilingual (FR/EN/AR/Darija) questions to a specialized agent."""
    if preferred_agent is not None:
        return preferred_agent
    low = message.lower()
    if any(
        k in low
        for k in (
            "margin",
            "marge",
            "profit",
            "expense",
            "financ",
            "tax",
            "tva",
            "الربح",
            "المالي",
            "هامش",
            "مصاريف",
        )
    ):
        return "finance_agent"
    if any(
        k in low
        for k in (
            "forecast",
            "predict",
            "prévision",
            "tendance",
            "demand",
            "توقع",
            "توقعات",
        )
    ):
        return "forecasting_agent"
    if any(
        k in low
        for k in (
            "supplier",
            "fournisseur",
            "cheapest",
            "best price",
            "meilleur prix",
            "purchase order",
            "bon de commande",
            "مورد",
            "فورنيسور",
            "أحسن ثمن",
            "تقدية",
        )
    ):
        return "procurement_agent"
    if any(
        k in low
        for k in (
            "stock",
            "inventory",
            "inventaire",
            "waste",
            "perte",
            "rupture",
            "low",
            "مخزون",
            "سطوك",
            "ضياع",
        )
    ):
        return "inventory_agent"
    if any(
        k in low
        for k in (
            "equipment",
            "machine",
            "maintenance",
            "repair",
            "matériel",
            "panne",
            "صيانة",
            "ماكينة",
            "عطب",
        )
    ):
        return "operations_agent"
    if any(
        k in low
        for k in (
            "shift",
            "schedule",
            "planning",
            "handover",
            "passation",
            "task",
            "tâche",
            "مناوبة",
            "شيفت",
            "خدامة",
        )
    ):
        return "workforce_agent"
    if any(
        k in low for k in ("promo", "marketing", "campaign", "campagne", "social", "ترويج", "حملة")
    ):
        return "marketing_agent"
    if any(
        k in low
        for k in ("customer", "client", "reservation", "réservation", "feedback", "زبون", "حجز")
    ):
        return "customer_experience_agent"
    if any(
        k in low
        for k in (
            "sell",
            "sales",
            "ventes",
            "best-selling",
            "revenue",
            "chiffre",
            "basket",
            "panier",
            "مبيعات",
            "مدخول",
            "بيع",
        )
    ):
        return "sales_analyst"
    return "owner_assistant"


@dataclass
class _ToolAuditDraft:
    agent_name: str
    tool_name: str
    required_permission: str
    authorized: bool
    latency_ms: int
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    error_code: str | None = None


async def _run_compare_supplier_prices(
    principal: AuthPrincipal,
) -> dict[str, Any]:
    """Read-only supplier catalogue price comparison strictly inside tenant RLS."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        sups = (
            (await db.execute(select(Supplier).where(Supplier.is_active.is_(True)))).scalars().all()
        )
        sup_map = {s.id: s.company_name for s in sups}
        cats = (
            (
                await db.execute(
                    select(SupplierCatalogueItem)
                    .where(SupplierCatalogueItem.is_available.is_(True))
                    .order_by(SupplierCatalogueItem.unit_price.asc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        pending_pos = (
            (
                await db.execute(
                    select(PurchaseOrder).where(PurchaseOrder.status == "pending_approval")
                )
            )
            .scalars()
            .all()
        )
        offers = [
            {
                "supplier_name": sup_map.get(c.supplier_id, "Supplier"),
                "item_name": c.item_name,
                "supplier_sku": c.supplier_sku,
                "unit_price": str(c.unit_price),
                "unit": c.unit,
                "currency": c.currency,
                "lead_time_days": c.lead_time_days,
            }
            for c in cats
        ]
        return {
            "supplier_count": len(sups),
            "pending_po_count": len(pending_pos),
            "best_price_offers": offers[:5],
        }


async def _resolve_response_locale(
    principal: AuthPrincipal, requested: AILocale | None
) -> AILocale:
    if requested is not None:
        return requested
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
        if user.preferred_ai_locale in ("fr", "en", "ar", "ary"):
            return cast(AILocale, user.preferred_ai_locale)
    return "fr"


async def ask_owner_assistant(
    payload: AIAssistantAskRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
) -> AIAssistantAskResponse:
    """Orchestrate a permission-scoped, tenant-isolated, audit-logged AI assistant turn."""
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # 1. Quota check + org currency resolution
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        currency = org.currency
        monthly_used = int(
            (
                await db.execute(
                    select(func.count(AIUsageLedger.id)).where(
                        AIUsageLedger.created_at >= month_start
                    )
                )
            ).scalar_one()
        )
        if monthly_used >= settings.ai_monthly_org_quota:
            raise AppError(
                code="ai_quota_exceeded",
                title="AI Monthly Quota Reached",
                detail=(
                    f"Your organization reached its monthly AI limit "
                    f"({settings.ai_monthly_org_quota} requests)."
                ),
                status_code=429,
            )

    response_locale = await _resolve_response_locale(principal, payload.response_locale)
    routed_agent = route_agent(payload.message, payload.preferred_agent)
    security_flags = detect_security_threats(payload.message)

    facts: dict[str, Any] = {}
    denied_permissions: list[str] = []
    tool_drafts: list[_ToolAuditDraft] = []
    suggested_actions: list[SuggestedApprovalAction] = []
    provenance: dict[str, Any] = {
        "data_source": "postgresql_live_ledger",
        "generated_at": now.isoformat(),
        "agent": routed_agent,
        "period_preset": payload.period_preset,
    }

    # 2. Execute strictly allowlisted, RBAC-checked deterministic backend tools (SKIP on threat!)
    if not security_flags:
        if routed_agent == "finance_agent":
            req_perm = "reports.financial.read"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_financial_summary",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"period": payload.period_preset},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                fin = await analytics_service.get_financial_summary(
                    principal,
                    period_preset=payload.period_preset,
                    branch_id=payload.branch_id,
                )
                facts["financial"] = {
                    "period_start": fin.provenance.period_start.isoformat(),
                    "period_end": fin.provenance.period_end.isoformat(),
                    "gross_sales_revenue": str(fin.gross_sales_revenue),
                    "net_sales_ex_tax": str(fin.net_sales_ex_tax),
                    "tax_collected": str(fin.tax_collected),
                    "approved_procurement_spend": str(fin.approved_procurement_spend),
                    "recorded_waste_cost": str(fin.recorded_waste_cost),
                    "equipment_maintenance_cost": str(fin.equipment_maintenance_cost),
                    "estimated_operating_margin_amount": str(fin.estimated_operating_margin_amount),
                    "estimated_operating_margin_percent": (
                        str(fin.estimated_operating_margin_percent)
                        if fin.estimated_operating_margin_percent is not None
                        else None
                    ),
                }
                provenance["assumptions"] = fin.provenance.assumptions
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_financial_summary",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"period": payload.period_preset},
                        output_summary={"gross_sales": str(fin.gross_sales_revenue)},
                    )
                )

        elif routed_agent == "inventory_agent":
            req_perm = "inventory.read"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_inventory_alerts",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                alerts = await inventory_service.get_inventory_alerts(principal)
                low_items = [a.item_name for a in alerts.alerts if a.alert_type == "low_stock"]
                facts["inventory"] = {
                    "low_stock_count": alerts.low_stock_count,
                    "expiring_soon_count": alerts.expiring_soon_count,
                    "unusual_change_count": alerts.unusual_change_count,
                    "low_stock_items": low_items,
                }
                if alerts.low_stock_count > 0:
                    suggested_actions.append(
                        SuggestedApprovalAction(
                            action_type="draft_purchase_order",
                            title="Review Low-Stock Reorder Drafts",
                            detail=(
                                f"{alerts.low_stock_count} inventory item(s) are at/below minimum "
                                "threshold. Review and approve purchase orders in Inventory."
                            ),
                            target_route="/inventory",
                            approval_required=True,
                        )
                    )
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_inventory_alerts",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={"low_stock_count": alerts.low_stock_count},
                    )
                )

        elif routed_agent == "procurement_agent":
            req_perm = "inventory.read"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="compare_supplier_prices",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                proc_data = await _run_compare_supplier_prices(principal)
                facts["procurement"] = proc_data
                if proc_data["pending_po_count"] > 0:
                    suggested_actions.append(
                        SuggestedApprovalAction(
                            action_type="approve_purchase_order",
                            title="Pending Purchase Order Approvals",
                            detail=(
                                f"{proc_data['pending_po_count']} purchase order(s) await explicit "
                                "owner approval."
                            ),
                            target_route="/inventory",
                            approval_required=True,
                        )
                    )
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="compare_supplier_prices",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={"offers_evaluated": len(proc_data["best_price_offers"])},
                    )
                )

        elif routed_agent == "operations_agent":
            req_perm = "equipment.manage"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_equipment_reminders",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                rems = await workforce_equipment_service.get_equipment_reminders(principal)
                facts["equipment"] = {
                    "overdue_count": rems.overdue_count,
                    "due_soon_count": rems.due_soon_count,
                    "open_incidents_count": rems.open_incidents_count,
                    "recurring_pattern_count": rems.recurring_pattern_count,
                }
                if rems.overdue_count > 0 or rems.open_incidents_count > 0:
                    suggested_actions.append(
                        SuggestedApprovalAction(
                            action_type="schedule_maintenance",
                            title="Inspect Overdue Equipment & Open Incidents",
                            detail="Review preventive schedule and technician visits in Equipment.",
                            target_route="/equipment",
                            approval_required=True,
                        )
                    )
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_equipment_reminders",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={},
                        output_summary={"overdue": rems.overdue_count},
                    )
                )

        elif routed_agent == "workforce_agent":
            req_perm = "org.read"
            t0 = time.perf_counter()
            shifts = await workforce_equipment_service.list_shifts(
                principal, branch_id=payload.branch_id
            )
            tasks = await workforce_equipment_service.list_tasks(
                principal, branch_id=payload.branch_id
            )
            handovers = await workforce_equipment_service.list_handovers(
                principal, branch_id=payload.branch_id
            )
            pending_t = sum(1 for tk in tasks if tk.status in ("pending", "in_progress"))
            facts["workforce"] = {
                "shifts_count": len(shifts),
                "pending_tasks_count": pending_t,
                "handovers_count": len(handovers),
            }
            tool_drafts.append(
                _ToolAuditDraft(
                    agent_name=routed_agent,
                    tool_name="get_workforce_summary",
                    required_permission=req_perm,
                    authorized=True,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                    input_summary={},
                    output_summary=facts["workforce"],
                )
            )

        elif routed_agent == "forecasting_agent":
            req_perm = "reports.operational.read"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="evaluate_sales_forecast",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"window_days": 30},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                ov30 = await analytics_service.get_analytics_overview(
                    principal, period_preset="30d", branch_id=payload.branch_id
                )
                active_days = [pt for pt in ov30.daily_series if pt.orders_count > 0]
                sufficient = len(active_days) >= MIN_FORECAST_ACTIVE_DAYS
                avg_rev = (
                    (
                        sum((pt.revenue for pt in active_days), Decimal("0.00"))
                        / Decimal(len(active_days))
                    ).quantize(TWO_DP, rounding=ROUND_HALF_UP)
                    if active_days
                    else Decimal("0.00")
                )
                avg_ord = (
                    (Decimal(ov30.orders_count) / Decimal(len(active_days))).quantize(
                        TWO_DP, rounding=ROUND_HALF_UP
                    )
                    if active_days
                    else Decimal("0.00")
                )
                facts["forecast"] = {
                    "sufficient_history": sufficient,
                    "active_order_days": len(active_days),
                    "minimum_days_required": MIN_FORECAST_ACTIVE_DAYS,
                    "avg_daily_revenue": str(avg_rev),
                    "avg_daily_orders": str(avg_ord),
                }
                provenance["confidence"] = "moderate" if sufficient else "insufficient_data"
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="evaluate_sales_forecast",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"window_days": 30},
                        output_summary={"sufficient_history": sufficient},
                    )
                )

        else:
            req_perm = "reports.operational.read"
            t0 = time.perf_counter()
            if req_perm not in principal.permissions:
                denied_permissions.append(req_perm)
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_sales_overview",
                        required_permission=req_perm,
                        authorized=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"period": payload.period_preset},
                        output_summary={},
                        error_code="permission_denied",
                    )
                )
            else:
                ov = await analytics_service.get_analytics_overview(
                    principal,
                    period_preset=payload.period_preset,
                    branch_id=payload.branch_id,
                )
                facts["overview"] = {
                    "period_start": ov.provenance.period_start.isoformat(),
                    "period_end": ov.provenance.period_end.isoformat(),
                    "total_revenue": str(ov.total_revenue),
                    "orders_count": ov.orders_count,
                    "average_basket": str(ov.average_basket),
                    "top_product_name": (
                        ov.top_products[0].product_name if ov.top_products else None
                    ),
                    "underperforming_product_name": (
                        ov.underperforming_products[0].product_name
                        if ov.underperforming_products
                        else None
                    ),
                    "low_stock_count": ov.low_stock_count,
                    "pending_po_approvals_count": ov.pending_po_approvals_count,
                    "open_maintenance_incidents_count": ov.open_maintenance_incidents_count,
                }
                if ov.pending_po_approvals_count > 0:
                    suggested_actions.append(
                        SuggestedApprovalAction(
                            action_type="approve_purchase_order",
                            title="Review Pending Purchase Orders",
                            detail=f"{ov.pending_po_approvals_count} PO(s) waiting for approval.",
                            target_route="/inventory",
                            approval_required=True,
                        )
                    )
                if routed_agent == "marketing_agent" and ov.underperforming_products:
                    slow = ov.underperforming_products[0].product_name
                    suggested_actions.append(
                        SuggestedApprovalAction(
                            action_type="draft_promotion",
                            title=f"Consider Promotion for {slow}",
                            detail=(
                                f"'{slow}' had the lowest sales volume in the period; "
                                "configure optional promotion pricing in Operations."
                            ),
                            target_route="/operations",
                            approval_required=True,
                        )
                    )
                tool_drafts.append(
                    _ToolAuditDraft(
                        agent_name=routed_agent,
                        tool_name="get_sales_overview",
                        required_permission=req_perm,
                        authorized=True,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        input_summary={"period": payload.period_preset},
                        output_summary={"orders_count": ov.orders_count},
                    )
                )

    # 3. Synthesize response through provider-independent AI Gateway
    gw_result = await synthesize_via_gateway(
        GatewaySynthesisRequest(
            user_message=payload.message,
            agent_name=routed_agent,
            locale=response_locale,
            currency=currency,
            facts=facts,
            denied_permissions=denied_permissions,
            security_flags=security_flags,
        ),
        settings=settings,
    )

    # 4. Persist conversation, messages, append-only tool audit & usage ledger
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        conv: AIConversation | None = None
        if payload.conversation_id is not None:
            conv = (
                await db.execute(
                    select(AIConversation).where(
                        AIConversation.id == payload.conversation_id,
                        AIConversation.user_id == principal.user_id,
                    )
                )
            ).scalar_one_or_none()
            if conv is None:
                raise AppError(
                    code="conversation_not_found",
                    title="Conversation Not Found",
                    detail="AI conversation does not exist for your user in this organization.",
                    status_code=404,
                )
        if conv is None:
            conv = AIConversation(
                organization_id=principal.organization_id,
                branch_id=payload.branch_id,
                user_id=principal.user_id,
                title=payload.message.strip()[:120],
                response_locale=response_locale,
            )
            db.add(conv)
            await db.flush()

        user_msg = AIMessage(
            organization_id=principal.organization_id,
            conversation_id=conv.id,
            role="user",
            agent_name=None,
            content=payload.message.strip(),
            response_locale=response_locale,
            security_flags=security_flags,
        )
        assistant_msg = AIMessage(
            organization_id=principal.organization_id,
            conversation_id=conv.id,
            role="assistant",
            agent_name=routed_agent,
            content=gw_result.content,
            response_locale=response_locale,
            provider_used=gw_result.provider_name,
            model_used=gw_result.model_name,
            prompt_version=gw_result.prompt_version,
            provenance=provenance,
            suggested_actions=[a.model_dump(mode="json") for a in suggested_actions],
            security_flags=security_flags,
        )
        db.add(user_msg)
        db.add(assistant_msg)
        await db.flush()

        persisted_tools: list[AIToolExecution] = []
        for draft in tool_drafts:
            row = AIToolExecution(
                organization_id=principal.organization_id,
                conversation_id=conv.id,
                message_id=assistant_msg.id,
                user_id=principal.user_id,
                agent_name=draft.agent_name,
                tool_name=draft.tool_name,
                required_permission=draft.required_permission,
                authorized=draft.authorized,
                latency_ms=draft.latency_ms,
                input_summary=draft.input_summary,
                output_summary=draft.output_summary,
                error_code=draft.error_code,
            )
            db.add(row)
            persisted_tools.append(row)

        db.add(
            AIUsageLedger(
                organization_id=principal.organization_id,
                user_id=principal.user_id,
                conversation_id=conv.id,
                provider_name=gw_result.provider_name,
                model_name=gw_result.model_name,
                fallback_used=gw_result.fallback_used,
                input_tokens=gw_result.input_tokens,
                output_tokens=gw_result.output_tokens,
                estimated_cost_usd=gw_result.estimated_cost_usd,
                latency_ms=gw_result.latency_ms,
            )
        )
        await db.flush()

        if security_flags or denied_permissions:
            await record_audit_event(
                db,
                action="ai.security_guard_triggered",
                resource_type="ai_conversation",
                resource_id=str(conv.id),
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                details={
                    "agent": routed_agent,
                    "security_flags": security_flags,
                    "denied_permissions": denied_permissions,
                },
            )

        return AIAssistantAskResponse(
            conversation_id=conv.id,
            routed_agent=routed_agent,
            reply=AIMessageResponse.model_validate(assistant_msg),
            tool_executions=[AIToolExecutionResponse.model_validate(t) for t in persisted_tools],
        )


async def list_conversations(principal: AuthPrincipal) -> list[AIConversationSummaryResponse]:
    """List only the requesting user's conversations inside the active organization."""
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        rows = (
            (
                await db.execute(
                    select(AIConversation)
                    .where(AIConversation.user_id == principal.user_id)
                    .order_by(AIConversation.updated_at.desc())
                    .limit(40)
                )
            )
            .scalars()
            .all()
        )
        return [AIConversationSummaryResponse.model_validate(r) for r in rows]


async def get_conversation_detail(
    conversation_id: uuid.UUID, *, principal: AuthPrincipal
) -> AIConversationDetailResponse:
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        conv = (
            await db.execute(
                select(AIConversation)
                .options(selectinload(AIConversation.messages))
                .where(
                    AIConversation.id == conversation_id,
                    AIConversation.user_id == principal.user_id,
                )
            )
        ).scalar_one_or_none()
        if conv is None:
            raise AppError(
                code="conversation_not_found",
                title="Conversation Not Found",
                detail="AI conversation does not exist for your user in this organization.",
                status_code=404,
            )
        return AIConversationDetailResponse(
            conversation=AIConversationSummaryResponse.model_validate(conv),
            messages=[AIMessageResponse.model_validate(m) for m in conv.messages],
        )


async def get_ai_usage_summary(
    principal: AuthPrincipal, *, settings: Settings
) -> AIUsageSummaryResponse:
    assert principal.organization_id is not None
    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        usage_rows = (
            (await db.execute(select(AIUsageLedger).where(AIUsageLedger.created_at >= month_start)))
            .scalars()
            .all()
        )
        tool_rows = (
            (
                await db.execute(
                    select(AIToolExecution).order_by(AIToolExecution.created_at.desc()).limit(20)
                )
            )
            .scalars()
            .all()
        )
        return AIUsageSummaryResponse(
            organization_id=principal.organization_id,
            monthly_request_count=len(usage_rows),
            monthly_request_quota=settings.ai_monthly_org_quota,
            total_input_tokens=sum(r.input_tokens for r in usage_rows),
            total_output_tokens=sum(r.output_tokens for r in usage_rows),
            total_estimated_cost_usd=sum(
                (r.estimated_cost_usd for r in usage_rows), Decimal("0.000000")
            ),
            active_provider=settings.ai_gateway_provider,
            fallback_provider="deterministic_local",
            recent_tool_executions=[AIToolExecutionResponse.model_validate(t) for t in tool_rows],
        )


def list_agent_catalog() -> list[AIAgentCatalogItem]:
    return list(AGENT_CATALOG)
