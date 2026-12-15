"""Chat endpoints: `/v1/chat` (JSON) and `/v1/chat/stream` (server-sent events)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from nenebot.api.schemas import ChatRequest, ChatResponse, ReferenceMeta
from nenebot.core.auth import require_api_token
from nenebot.runtime import RuntimeServices
from nenebot.services.chat_orchestrator import generate_chat_turn, prepare_chat_turn

logger = logging.getLogger(__name__)

STREAM_ERROR_MESSAGE = "（宁宁的思绪突然断开了……）"

chat_router = APIRouter(prefix="/v1", tags=["Chat"], dependencies=[Depends(require_api_token)])


def get_services(request: Request) -> RuntimeServices:
    services: RuntimeServices = request.app.state.services
    return services


def _references(contexts: list[dict[str, Any]]) -> list[ReferenceMeta]:
    return [
        ReferenceMeta(
            historical_query=context.get("query_text", ""),
            bot_response=context.get("bot_response", ""),
            similarity_score=context.get("similarity_score", 0.0),
        )
        for context in contexts
    ]


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@chat_router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    services: RuntimeServices = Depends(get_services),
) -> ChatResponse:
    """Return the whole reply in one response."""
    result = await generate_chat_turn(
        query=body.query,
        session_id=body.session_id,
        top_k=body.top_k,
        rag=services.rag_pipeline,
        llm=services.llm_client,
        sessions=services.session_store,
    )
    return ChatResponse(
        reply=result.reply,
        session_id=result.session_id,
        references=_references(result.contexts),
    )


@chat_router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    services: RuntimeServices = Depends(get_services),
) -> StreamingResponse:
    """Stream the reply as server-sent events.

    Events, in order: `meta` (session id and references), any number of
    `chunk` (reply text), `error` (only if generation failed), then `done`.
    """
    prepared = await asyncio.to_thread(
        prepare_chat_turn,
        query=body.query,
        session_id=body.session_id,
        top_k=body.top_k,
        rag=services.rag_pipeline,
        sessions=services.session_store,
    )
    meta = {
        "type": "meta",
        "session_id": prepared.session_id,
        "references": [ref.model_dump() for ref in _references(prepared.contexts)],
    }

    async def events() -> AsyncIterator[str]:
        yield _sse(meta)
        parts: list[str] = []
        try:
            async for chunk in services.llm_client.chat_stream(prepared.messages):
                parts.append(chunk)
                yield _sse({"type": "chunk", "content": chunk})
            await asyncio.to_thread(
                services.session_store.add_turn, prepared.session_id, body.query, "".join(parts)
            )
        except Exception:
            logger.exception("chat_stream_failed", extra={"session_id": prepared.session_id})
            yield _sse({"type": "error", "message": STREAM_ERROR_MESSAGE})
        yield _sse({"type": "done"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
