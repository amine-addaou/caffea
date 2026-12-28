"""Pydantic v2 schemas for Phase 8 AI Gateway, Owner Assistant & specialized agents."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AILocale = Literal["fr", "en", "ar", "ary"]
AgentName = Literal[
    "owner_assistant",
    "sales_analyst",
    "inventory_agent",
    "procurement_agent",
    "workforce_agent",
    "operations_agent",
    "finance_agent",
    "forecasting_agent",
    "customer_experience_agent",
    "marketing_agent",
]


class AIAssistantAskRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    conversation_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    preferred_agent: AgentName | None = None
    response_locale: AILocale | None = None
    period_preset: Literal["today", "7d", "30d"] = "7d"
    page_context: Literal[
        "dashboard", "analytics", "inventory", "operations", "workforce", "employees",
        "equipment", "customers", "automations", "billing", "profile", "vision",
        "supplier-portal", "assistant", "onboarding",
    ] | None = None
    help_mode: bool = False


class SuggestedApprovalAction(BaseModel):
    """Proposed operational action — always requires explicit human execution/approval."""

    action_type: str
    title: str
    detail: str
    target_route: str
    approval_required: bool = True


class AIToolExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_name: str
    tool_name: str
    required_permission: str
    authorized: bool
    latency_ms: int
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    error_code: str | None
    created_at: datetime


class AIMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    agent_name: str | None
    content: str
    response_locale: str
    provider_used: str | None
    model_used: str | None
    prompt_version: str | None
    provenance: dict[str, Any]
    suggested_actions: list[dict[str, Any]]
    security_flags: list[str]
    created_at: datetime


class AIConversationSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    branch_id: uuid.UUID | None
    title: str
    response_locale: str
    created_at: datetime
    updated_at: datetime


class AIConversationDetailResponse(BaseModel):
    conversation: AIConversationSummaryResponse
    messages: list[AIMessageResponse]


class AIAssistantAskResponse(BaseModel):
    conversation_id: uuid.UUID
    routed_agent: AgentName
    reply: AIMessageResponse
    tool_executions: list[AIToolExecutionResponse]


class AIUsageSummaryResponse(BaseModel):
    organization_id: uuid.UUID
    monthly_request_count: int
    monthly_request_quota: int
    total_input_tokens: int
    total_output_tokens: int
    total_estimated_cost_usd: Decimal
    active_provider: str
    fallback_provider: str
    recent_tool_executions: list[AIToolExecutionResponse]


class AIAgentCatalogItem(BaseModel):
    agent_name: AgentName
    required_permissions: list[str]
    capabilities: list[str]
    autonomous_mutations_allowed: bool = False
