"""Phase 8 API routes: AI Owner Assistant, specialized agents, conversations & usage metering."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from app.ai import orchestrator
from app.api.dependencies import AuthPrincipal, require_permission
from app.core.config import Settings, get_settings
from app.schemas.phase8 import (
    AIAgentCatalogItem,
    AIAssistantAskRequest,
    AIAssistantAskResponse,
    AIConversationDetailResponse,
    AIConversationSummaryResponse,
    AIUsageSummaryResponse,
)

router = APIRouter(tags=["ai_platform"])


@router.get("/ai/agents", response_model=list[AIAgentCatalogItem])
async def list_ai_agents(
    _principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
) -> list[AIAgentCatalogItem]:
    return orchestrator.list_agent_catalog()


@router.post("/ai/assistant/ask", response_model=AIAssistantAskResponse)
async def ask_ai_assistant(
    payload: AIAssistantAskRequest,
    principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
    settings: Settings = Depends(get_settings),
) -> AIAssistantAskResponse:
    return await orchestrator.ask_owner_assistant(payload, principal=principal, settings=settings)


@router.get("/ai/conversations", response_model=list[AIConversationSummaryResponse])
async def list_ai_conversations(
    principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
) -> list[AIConversationSummaryResponse]:
    return await orchestrator.list_conversations(principal)


@router.get("/ai/conversations/{conversation_id}", response_model=AIConversationDetailResponse)
async def get_ai_conversation(
    conversation_id: uuid.UUID,
    principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
) -> AIConversationDetailResponse:
    return await orchestrator.get_conversation_detail(conversation_id, principal=principal)


@router.get("/ai/usage", response_model=AIUsageSummaryResponse)
async def get_ai_usage(
    principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
    settings: Settings = Depends(get_settings),
) -> AIUsageSummaryResponse:
    return await orchestrator.get_ai_usage_summary(principal, settings=settings)
