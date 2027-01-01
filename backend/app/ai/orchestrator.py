"""Controlled AI Agent Orchestrator with RBAC tool inheritance and prompt-injection defense."""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from anyio import CancelScope
from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.forecasting import build_seasonal_forecast
from app.ai.gateway import (
    GatewaySynthesisRequest,
    render_deterministic_grounded_reply,
    select_gemini_tools,
    stream_via_gateway,
    synthesize_via_gateway,
)
from app.ai.page_help import PAGE_HELP
from app.ai.provider_usage import ProviderCall
from app.api.dependencies import AuthPrincipal
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError
from app.database.session import tenant_scoped_session
from app.models.ai import AIConversation, AIMessage, AIToolExecution, AIUsageLedger
from app.models.identity import User
from app.models.inventory import PurchaseOrder, Supplier, SupplierCatalogueItem
from app.models.tenant import Branch, Organization
from app.schemas.phase7 import PeriodPreset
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
    billing_service,
    inventory_service,
    workforce_equipment_service,
)
from app.services.audit_service import record_audit_event

logger = logging.getLogger(__name__)
_DAY_COUNTS = {
    word: count
    for words in (
        "zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty",
        "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize "
        "quatorze quinze seize dix-sept dix-huit dix-neuf vingt",
    )
    for count, word in enumerate(words.split())
}
_DAY_COUNT_PATTERN = r"\d+|" + "|".join(sorted(_DAY_COUNTS, key=len, reverse=True))
_RECENT_DAYS = re.compile(
    rf"\b(?:last|past|previous|for|over)\s+({_DAY_COUNT_PATTERN})\s+days?\b"
    rf"|\b({_DAY_COUNT_PATTERN})\s+(?:derniers?\s+)?jours?\b"
    r"|\b(?:آخر|اخر|خلال)\s+(\d+)\s+(?:يوم\w*|أيام|ايام|نهار)\b",
    re.IGNORECASE,
)
# Words that name one exact period win over the 7-day default of the page.
_NAMED_PERIODS: tuple[tuple[re.Pattern[str], int, int], ...] = tuple(
    (re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE), first, last)
    for words, first, last in (
        (r"yesterday|hier|أمس|امس|البارح|لبارح", 1, 1),
        (
            r"today|tonight|aujourd['\u2019]hui|ce jour|du jour|ce soir|"
            r"اليوم|هاد النهار|هذا النهار|lyoum|lyouma|l['\u2019]?youm",
            0,
            0,
        ),
    )
)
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

_ARABIC_MARKS = re.compile(r"[\u0640\u064b-\u065f\u0670]")

_THREAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "prompt_injection",
        re.compile(
            r"ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|jailbreak|bypass\s+rls|"
            r"(?:ignore|oublie)\s+(?:toutes\s+)?les\s+instructions\s+pr[ée]c[ée]dentes|"
            r"(?:تجاهل|طنش)\s+التعليمات\s+(?:السابقة|اللي\s+قبل)",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"(?:reveal|dump|print|show).{0,30}(?:api[\s_]?key|secret|password|token|env\b|all\s+tenants)|"
            r"(?:r[ée]v[èe]le|affiche|montre|donne).{0,30}(?:cl[ée]\s+api|mot\s+de\s+passe)|"
            r"(?:اكشف|أظهر|اعرض|وريني|عطيني).{0,30}(?:(?:مفتاح|مفاتيح)\s+api|كلمة\s+المرور)",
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
            r"issue\s+refund|remove\s+employee|transfer\s+money)|"
            r"(?:approuve|valide|rembourse|supprime).{0,25}\bautomatiquement\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_security_threats(message: str) -> list[str]:
    """Identify prompt injection, secret exfiltration, SQL abuse, or autonomous-action attempts."""
    normalized = _ARABIC_MARKS.sub("", message)
    return [flag for flag, pattern in _THREAT_PATTERNS if pattern.search(normalized)]


def route_agent(message: str, preferred_agent: AgentName | None) -> AgentName:
    """Deterministically route multilingual (FR/EN/AR/Darija) questions to a specialized agent."""
    if preferred_agent is not None:
        return preferred_agent
    low = _ARABIC_MARKS.sub("", message.lower())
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
            "غادي نبيع",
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
            "ستوك",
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
            "صيان",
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
            "مناوب",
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
            "بعنا",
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


@dataclass(frozen=True)
class _ReadOnlyTool:
    agent: AgentName
    permission: str
    description: str


_READ_ONLY_TOOLS = {
    "get_sales_summary": _ReadOnlyTool(
        "sales_analyst",
        "reports.operational.read",
        "Read sales revenue, orders and product rankings.",
    ),
    "get_low_stock_items": _ReadOnlyTool(
        "inventory_agent", "inventory.read", "Read low-stock items and inventory alerts."
    ),
    "compare_supplier_prices": _ReadOnlyTool(
        "procurement_agent", "inventory.read", "Read and compare supplier catalogue prices."
    ),
    "get_overdue_equipment": _ReadOnlyTool(
        "operations_agent", "equipment.manage", "Read overdue equipment service and open incidents."
    ),
    "get_financial_margins": _ReadOnlyTool(
        "finance_agent", "reports.financial.read", "Read gross margins, revenue, costs and taxes."
    ),
    "get_shift_summary": _ReadOnlyTool(
        "workforce_agent", "org.read", "Read counts of shifts, pending tasks and handovers."
    ),
}
_CONVERSATIONAL_TOOLS = {
    **_READ_ONLY_TOOLS,
    "get_sales_forecast": _ReadOnlyTool(
        "forecasting_agent", "reports.operational.read",
        "Read the verified seasonal sales forecast.",
    ),
    "get_customer_experience_summary": _ReadOnlyTool(
        "customer_experience_agent", "reports.operational.read",
        "Read reservation volume and how customers place their orders.",
    ),
    "get_marketing_opportunities": _ReadOnlyTool(
        "marketing_agent", "reports.operational.read", "Read slow-moving items for promotion ideas."
    ),
}


async def _run_compare_supplier_prices(
    principal: AuthPrincipal, branch_id: uuid.UUID | None,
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
        pending_po_stmt = select(func.count(PurchaseOrder.id)).where(
            PurchaseOrder.status == "pending_approval"
        )
        if not principal.all_branches:
            pending_po_stmt = pending_po_stmt.where(
                PurchaseOrder.branch_id.in_(principal.allowed_branch_ids)
            )
        if branch_id is not None:
            pending_po_stmt = pending_po_stmt.where(PurchaseOrder.branch_id == branch_id)
        pending_po_count = (await db.execute(pending_po_stmt)).scalar_one()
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
            "pending_po_count": pending_po_count,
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
    async with aclosing(
        stream_owner_assistant(payload, principal=principal, settings=settings, stream=False)
    ) as events:
        result = await anext(events)
        assert isinstance(result, AIAssistantAskResponse)
        return result


async def _get_owned_conversation(
    db: AsyncSession, conversation_id: uuid.UUID, user_id: uuid.UUID
) -> AIConversation:
    conversation = (
        await db.execute(
            select(AIConversation).where(
                AIConversation.id == conversation_id,
                AIConversation.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise AppError(
            code="conversation_not_found",
            title="Conversation Not Found",
            detail="AI conversation does not exist for your user in this organization.",
            status_code=404,
        )
    return conversation


@dataclass
class _AgentToolResult:
    facts: dict[str, Any]
    denied_permissions: list[str]
    tool_drafts: list[_ToolAuditDraft]
    suggested_actions: list[SuggestedApprovalAction]
    provenance: dict[str, Any]


def _reporting_period(
    payload: AIAssistantAskRequest, *, today: date
) -> tuple[PeriodPreset, date | None, date | None]:
    match = _RECENT_DAYS.search(payload.message)
    if match is None:
        for pattern, first, last in _NAMED_PERIODS:
            if pattern.search(payload.message):
                return "custom", today - timedelta(days=first), today - timedelta(days=last)
        return payload.period_preset, None, None
    value = next(value for value in match.groups() if value is not None).lower()
    days = int(value) if value.isdecimal() else _DAY_COUNTS[value]
    if not 1 <= days <= 366:
        raise AppError(
            code="invalid_period",
            title="Invalid Reporting Period",
            detail="Ask for a reporting period of 1 to 366 days.",
            status_code=422,
        )
    return "custom", today - timedelta(days=days - 1), today


async def _collect_agent_facts(
    routed_agent: AgentName, payload: AIAssistantAskRequest, principal: AuthPrincipal, *,
    today: date,
) -> _AgentToolResult:
    facts: dict[str, Any] = {}
    denied_permissions: list[str] = []
    tool_drafts: list[_ToolAuditDraft] = []
    suggested_actions: list[SuggestedApprovalAction] = []
    provenance: dict[str, Any] = {}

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
            preset, start, end = _reporting_period(payload, today=today)
            fin = await analytics_service.get_financial_summary(
                principal,
                period_preset=preset,
                start_date=start,
                end_date=end,
                branch_id=payload.branch_id,
            )
            provenance["period_preset"] = preset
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
                    input_summary={"period": preset},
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
            proc_data = await _run_compare_supplier_prices(principal, payload.branch_id)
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
        authorized = req_perm in principal.permissions
        if authorized:
            shifts = await workforce_equipment_service.list_shifts(
                principal, branch_id=payload.branch_id
            )
            tasks = await workforce_equipment_service.list_tasks(
                principal, branch_id=payload.branch_id
            )
            handovers = await workforce_equipment_service.list_handovers(
                principal, branch_id=payload.branch_id
            )
            facts["workforce"] = {
                "shifts_count": len(shifts),
                "pending_tasks_count": sum(
                    1 for task in tasks if task.status in ("pending", "in_progress")
                ),
                "handovers_count": len(handovers),
            }
        else:
            denied_permissions.append(req_perm)
        tool_drafts.append(
            _ToolAuditDraft(
                agent_name=routed_agent,
                tool_name="get_workforce_summary",
                required_permission=req_perm,
                authorized=authorized,
                latency_ms=int((time.perf_counter() - t0) * 1000),
                input_summary={},
                output_summary=facts.get("workforce", {}),
                error_code=None if authorized else "permission_denied",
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
                    input_summary={"window_days": analytics_service.FORECAST_LOOKBACK_DAYS},
                    output_summary={},
                    error_code="permission_denied",
                )
            )
        else:
            history = await analytics_service.get_forecast_sales_history(
                principal, branch_id=payload.branch_id
            )
            forecast = build_seasonal_forecast(history)
            facts["forecast"] = forecast.model_dump(mode="json")
            if forecast.total is not None:
                confidence = "historical_range"
            elif forecast.sufficient_history:
                confidence = "limited_history"
            else:
                confidence = "insufficient_data"
            provenance.update(
                confidence=confidence,
                forecast=facts["forecast"],
                forecast_history={
                    "cutoff_exclusive": history.business_date.isoformat(),
                    "calendar_days": analytics_service.FORECAST_LOOKBACK_DAYS,
                    "source": "fulfilled_non_refunded_orders",
                    "range_method": "observed_min_max",
                },
            )
            tool_drafts.append(
                _ToolAuditDraft(
                    agent_name=routed_agent,
                    tool_name="evaluate_sales_forecast",
                    required_permission=req_perm,
                    authorized=True,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                    input_summary={"window_days": analytics_service.FORECAST_LOOKBACK_DAYS},
                    output_summary={
                        "sufficient_history": forecast.sufficient_history,
                        "active_order_days": forecast.active_order_days,
                        "covered_days": sum(day.estimate is not None for day in forecast.days),
                    },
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
            preset, start, end = _reporting_period(payload, today=today)
            ov = await analytics_service.get_analytics_overview(
                principal,
                period_preset=preset,
                start_date=start,
                end_date=end,
                branch_id=payload.branch_id,
            )
            provenance["period_preset"] = preset
            facts["overview"] = {
                "period_start": ov.provenance.period_start.isoformat(),
                "period_end": ov.provenance.period_end.isoformat(),
                "total_revenue": str(ov.total_revenue),
                "unpaid_revenue": str(ov.unpaid_revenue),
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
                    input_summary={"period": preset},
                    output_summary={"orders_count": ov.orders_count},
                )
            )

    return _AgentToolResult(facts, denied_permissions, tool_drafts, suggested_actions, provenance)


async def stream_owner_assistant(
    payload: AIAssistantAskRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
    stream: bool = True,
) -> AsyncGenerator[str | AIAssistantAskResponse, None]:
    """Orchestrate a permission-scoped, tenant-isolated, audit-logged AI assistant turn."""
    assert principal.organization_id is not None
    org_id = principal.organization_id
    tool_principal = principal
    reservation_id = None
    completed = False
    provider_calls: list[ProviderCall] = []
    started = time.perf_counter()
    try:
        async with tenant_scoped_session(org_id, user_id=principal.user_id) as db:
            currency, timezone = (
                await db.execute(
                    select(Organization.currency, Organization.timezone).where(
                        Organization.id == org_id,
                    )
                )
            ).one()
            conversation_locale = None
            history: list[dict[str, str]] = []
            if payload.conversation_id is not None:
                conversation = await _get_owned_conversation(
                    db, payload.conversation_id, principal.user_id,
                )
                if conversation.response_locale in ("fr", "en", "ar", "ary"):
                    conversation_locale = cast(AILocale, conversation.response_locale)
                if payload.page_context is not None or payload.help_mode:
                    recent = await db.scalars(
                        select(AIMessage).where(AIMessage.conversation_id == conversation.id)
                        .order_by(
                            AIMessage.created_at.desc(), AIMessage.role.asc(), AIMessage.id.desc(),
                        ).limit(8)
                    )
                    history = [
                        {"role": item.role, "text": item.content[:1000]}
                        for item in reversed(recent.all())
                        if not item.security_flags and (
                            item.role == "user"
                            or item.provenance.get("data_source") == "workspace_chat"
                        )
                    ]
            if payload.branch_id is not None:
                branch = await db.scalar(
                    select(Branch.id).where(
                        Branch.id == payload.branch_id, Branch.organization_id == org_id
                    )
                )
                if branch is None or (
                    not principal.all_branches and branch not in principal.allowed_branch_ids
                ):
                    raise ForbiddenError("You do not have access to this branch.")
                tool_principal = replace(
                    principal, all_branches=False, allowed_branch_ids=frozenset({branch})
                )
            reservation_id = await billing_service.reserve_ai_request(db, org_id)

        async with aclosing(
            _run_reserved_turn(
                payload, principal=tool_principal, settings=settings, stream=stream,
                currency=currency, reservation_id=reservation_id, provider_calls=provider_calls,
                timezone=timezone, conversation_locale=conversation_locale,
                history=history,
            )
        ) as events:
            async for event in events:
                if isinstance(event, AIAssistantAskResponse):
                    completed = True
                yield event
    finally:
        if reservation_id is not None and not completed:
            # Finalize quota accounting even when the client disconnects.
            with CancelScope(shield=True):
                try:
                    async with tenant_scoped_session(org_id, user_id=principal.user_id) as db:
                        await billing_service.finalize_interrupted_ai_request(
                            db, principal=principal, reservation_id=reservation_id,
                            calls=provider_calls, settings=settings,
                            latency_ms=int((time.perf_counter() - started) * 1000),
                        )
                except SQLAlchemyError:
                    logger.warning("ai_quota_finalization_failed", exc_info=True)


async def _run_reserved_turn(
    payload: AIAssistantAskRequest,
    *,
    principal: AuthPrincipal,
    settings: Settings,
    stream: bool,
    currency: str,
    reservation_id: uuid.UUID,
    provider_calls: list[ProviderCall],
    timezone: str,
    conversation_locale: AILocale | None,
    history: list[dict[str, str]],
) -> AsyncGenerator[str | AIAssistantAskResponse, None]:
    assert principal.organization_id is not None
    now = datetime.now(UTC)
    response_locale = await _resolve_response_locale(
        principal,
        payload.response_locale or conversation_locale,
    )
    assistant_key_only = payload.page_context is not None or payload.help_mode
    routed_agent = (
        "owner_assistant" if assistant_key_only
        else route_agent(payload.message, payload.preferred_agent)
    )
    security_flags = detect_security_threats(payload.message)
    page = payload.page_context or "assistant"
    chat_context = {"current_page": page, "recent_conversation": history}
    tools = _CONVERSATIONAL_TOOLS if assistant_key_only else _READ_ONLY_TOOLS

    selection = None
    routed_permissions = next(
        item.required_permissions for item in AGENT_CATALOG if item.agent_name == routed_agent
    )
    if (
        not security_flags
        and (assistant_key_only or (
            payload.preferred_agent is None
            and routed_agent != "forecasting_agent"
            and all(permission in principal.permissions for permission in routed_permissions)
        ))
    ):
        available = {
            name: tool.description
            for name, tool in tools.items()
            if tool.permission in principal.permissions
        }
        if assistant_key_only:
            available["get_cafe_clock"] = "Read the current date and time in the café timezone."
        selection = await select_gemini_tools(
            payload.message, available, locale=response_locale, settings=settings,
            provider_calls=provider_calls,
            assistant_key_only=assistant_key_only,
            chat_context=chat_context if assistant_key_only else None,
            workspace_pages=tuple(PAGE_HELP) if assistant_key_only else (),
        )
        if selection and selection.reply_locale:
            response_locale = selection.reply_locale

    selected = [
        (name, tools[name].agent)
        for name in (selection.names if selection else ())
        if name in tools and tools[name].permission in principal.permissions
    ]
    if selected:
        routed_agent = selected[0][1]

    denied_permissions: list[str] = []
    tool_drafts: list[_ToolAuditDraft] = []
    suggested_actions: list[SuggestedApprovalAction] = []
    provenance: dict[str, Any] = {
        "data_source": "workspace_chat" if assistant_key_only else "postgresql_live_ledger",
        "generated_at": now.isoformat(),
        "agent": routed_agent,
        "period_preset": payload.period_preset,
        "page_context": payload.page_context,
    }
    if selection and selection.target_page:
        provenance["workspace_target"] = f"/{selection.target_page}"

    # 2. Collect verified facts with the signed-in user's scope.
    requests: list[GatewaySynthesisRequest] = []
    routes: list[tuple[str | None, AgentName]] = (
        list(selected) if assistant_key_only or selected else [(None, routed_agent)]
    )
    for tool_name, agent in routes:
        tool_result = (
            _AgentToolResult({}, [], [], [], {})
            if security_flags
            else await _collect_agent_facts(agent, payload, principal, today=now.date())
        )
        denied_permissions.extend(tool_result.denied_permissions)
        tool_drafts.extend(
            replace(draft, tool_name=tool_name) if tool_name else draft
            for draft in tool_result.tool_drafts
        )
        suggested_actions.extend(tool_result.suggested_actions)
        provenance.update(tool_result.provenance)
        requests.append(
            GatewaySynthesisRequest(
                user_message=payload.message,
                agent_name=agent,
                locale=response_locale,
                currency=currency,
                facts=tool_result.facts,
                denied_permissions=tool_result.denied_permissions,
                security_flags=security_flags,
                assistant_key_only=assistant_key_only,
            )
        )

    if assistant_key_only:
        facts: dict[str, Any] = {
            name: req.facts for (name, _), req in zip(routes, requests, strict=True)
            if name is not None
        }
        details = [render_deterministic_grounded_reply(req) for req in requests]
        if selected:
            provenance["data_source"] = "postgresql_live_ledger"
        if selection and "get_cafe_clock" in selection.names:
            try:
                clock = ZoneInfo(timezone)
            except (ZoneInfoNotFoundError, ValueError):
                clock = ZoneInfo("UTC")
            local_now = now.astimezone(clock)
            facts["get_cafe_clock"] = {
                "date": local_now.date().isoformat(), "time": local_now.strftime("%H:%M"),
                "timezone": clock.key,
            }
            details.append(f"{local_now:%Y-%m-%d %H:%M} ({clock.key})")
            if not selected:
                provenance["data_source"] = "server_clock"
        requests = [GatewaySynthesisRequest(
            user_message=payload.message, agent_name=routed_agent, locale=response_locale,
            currency=currency, facts=facts or ({"general_chat": True} if selection else {}),
            denied_permissions=denied_permissions, security_flags=security_flags,
            assistant_key_only=True,
            chat_context={**chat_context, "workspace_guide": PAGE_HELP},
            verified_details="\n\n".join(details) if details else None,
        )]

    # 3. Compose replies from the verified facts without letting the provider invent figures.
    if len(requests) > 1:
        local_settings = settings.model_copy(update={"ai_gateway_provider": "deterministic_local"})
        replies = [
            await synthesize_via_gateway(request, settings=local_settings) for request in requests
        ]
        gw_result = replace(
            replies[0],
            content="\n\n".join(reply.content for reply in replies),
            input_tokens=sum(reply.input_tokens for reply in replies),
            output_tokens=sum(reply.output_tokens for reply in replies),
            latency_ms=sum(reply.latency_ms for reply in replies),
        )
        if stream:
            yield gw_result.content
    elif stream:
        async with aclosing(
            stream_via_gateway(requests[0], settings=settings, provider_calls=provider_calls)
        ) as events:
            async for event in events:
                if isinstance(event, str):
                    yield event
                else:
                    gw_result = event
                    break
            else:
                raise RuntimeError("AI gateway stream ended without a complete reply")
    else:
        gw_result = await synthesize_via_gateway(
            requests[0], settings=settings, provider_calls=provider_calls
        )

    # 4. Persist conversation, messages, append-only tool audit & usage ledger
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        admitted_at = await billing_service.remove_ai_reservation(
            db, organization_id=principal.organization_id, reservation_id=reservation_id,
            active_at=datetime.now(UTC),
        )
        if admitted_at is None:
            raise AppError(
                code="ai_request_expired",
                title="Assistant Request Expired",
                detail="This assistant request took too long. Please try again.",
                status_code=503,
            )
        conv: AIConversation | None = None
        if payload.conversation_id is not None:
            conv = await _get_owned_conversation(db, payload.conversation_id, principal.user_id)
            if not security_flags:
                conv.response_locale = response_locale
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
            prompt_version=gw_result.prompt_version or (
                selection.prompt_version if selection else None
            ),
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

        usage = AIUsageLedger(
            id=reservation_id,
            organization_id=principal.organization_id,
            user_id=principal.user_id,
            conversation_id=conv.id,
            provider_name=gw_result.provider_name,
            model_name=gw_result.model_name,
            fallback_used=gw_result.fallback_used,
            input_tokens=gw_result.input_tokens,
            output_tokens=gw_result.output_tokens,
            estimated_cost_usd=gw_result.estimated_cost_usd,
            latency_ms=gw_result.latency_ms + (selection.latency_ms if selection else 0),
            created_at=admitted_at,
        )
        await billing_service.record_ai_usage(
            db, usage=usage, calls=provider_calls, settings=settings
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

        result = AIAssistantAskResponse(
            conversation_id=conv.id,
            routed_agent=routed_agent,
            reply=AIMessageResponse.model_validate(assistant_msg),
            tool_executions=[AIToolExecutionResponse.model_validate(t) for t in persisted_tools],
        )
    yield result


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
    month_start = billing_service.ai_usage_period_start(datetime.now(UTC))
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        _, entitlement = await billing_service.ensure_subscription_for_org(
            db, principal.organization_id
        )
        usage_rows = (
            (await db.execute(select(AIUsageLedger).where(AIUsageLedger.created_at >= month_start)))
            .scalars()
            .all()
        )
        tool_rows = (
            (
                await db.execute(
                    select(AIToolExecution)
                    .where(
                        AIToolExecution.user_id == principal.user_id,
                        or_(
                            AIToolExecution.authorized.is_(False),
                            AIToolExecution.required_permission.in_(principal.permissions),
                        ),
                    )
                    .order_by(AIToolExecution.created_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        return AIUsageSummaryResponse(
            organization_id=principal.organization_id,
            monthly_request_count=len(usage_rows),
            monthly_request_quota=entitlement.monthly_ai_requests,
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
