"""Phase 8 API routes: AI Owner Assistant, specialized agents, conversations & usage metering."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import aclosing

from anyio import CancelScope
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from starlette.types import Send

from app.ai import orchestrator
from app.api.dependencies import AuthPrincipal, require_permission
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.schemas.phase8 import (
    AIAgentCatalogItem,
    AIAssistantAskRequest,
    AIAssistantAskResponse,
    AIConversationDetailResponse,
    AIConversationSummaryResponse,
    AIUsageSummaryResponse,
)

router = APIRouter(tags=["ai_platform"])


class _AssistantStreamingResponse(StreamingResponse):
    async def stream_response(self, send: Send) -> None:
        try:
            await super().stream_response(send)
        finally:
            # A disconnect during send leaves Starlette's iterator paused at a yield.
            if isinstance(self.body_iterator, AsyncGenerator):
                with CancelScope(shield=True):
                    await self.body_iterator.aclose()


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


@router.post("/ai/assistant/ask/stream", response_class=StreamingResponse)
async def stream_ai_assistant(
    payload: AIAssistantAskRequest,
    principal: AuthPrincipal = Depends(require_permission("ai.assistant.use")),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        async with aclosing(
            orchestrator.stream_owner_assistant(payload, principal=principal, settings=settings)
        ) as reply:
            try:
                async for event in reply:
                    if isinstance(event, str):
                        content = json.dumps({"text": event}, ensure_ascii=False)
                        yield f"event: delta\ndata: {content}\n\n"
                    else:
                        yield f"event: complete\ndata: {event.model_dump_json()}\n\n"
            except AppError as exc:
                problem = json.dumps(
                    {"status": exc.status_code, "code": exc.code, "detail": exc.detail}
                )
                yield f"event: error\ndata: {problem}\n\n"

    return _AssistantStreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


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
