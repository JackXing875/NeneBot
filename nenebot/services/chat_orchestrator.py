"""One chat turn: language choice, retrieval, prompt, LLM call and history update.

Shared by the HTTP API, the Telegram adapter and the evaluation tools.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from nenebot.infrastructure.llm_base import BaseLLMClient
from nenebot.services.language_mode import resolve_reply_language
from nenebot.services.rag_pipeline import RAGPipeline
from nenebot.services.session_store import SessionStore


@dataclass
class PreparedChatTurn:
    """Everything needed to call the LLM for one turn."""

    session_id: str
    contexts: list[dict[str, Any]]
    messages: list[dict[str, str]]
    response_language: str


@dataclass
class ChatTurnResult:
    reply: str
    session_id: str
    contexts: list[dict[str, Any]]
    messages: list[dict[str, str]]


def prepare_chat_turn(
    *,
    query: str,
    session_id: str | None,
    top_k: int,
    rag: RAGPipeline,
    sessions: SessionStore,
) -> PreparedChatTurn:
    """Blocking (embedding + session I/O): run it in a worker thread from async code."""
    session_id = sessions.get_or_create(session_id)
    history = sessions.get_history(session_id)
    stored_language = sessions.get_preferred_language(session_id)
    language = resolve_reply_language(
        query, default=rag.character.language, stored_preference=stored_language
    )
    if language.persist_language:
        sessions.set_preferred_language(session_id, language.persist_language)

    messages, contexts = rag.process_query(
        query, top_k, history, response_language=language.response_language
    )
    return PreparedChatTurn(
        session_id=session_id,
        contexts=contexts,
        messages=messages,
        response_language=language.response_language,
    )


async def generate_chat_turn(
    *,
    query: str,
    session_id: str | None,
    top_k: int,
    rag: RAGPipeline,
    llm: BaseLLMClient,
    sessions: SessionStore,
) -> ChatTurnResult:
    """Run a full turn and store it in the session history."""
    prepared = await asyncio.to_thread(
        prepare_chat_turn,
        query=query,
        session_id=session_id,
        top_k=top_k,
        rag=rag,
        sessions=sessions,
    )
    reply = await llm.chat(prepared.messages)
    await asyncio.to_thread(sessions.add_turn, prepared.session_id, query, reply)
    return ChatTurnResult(
        reply=reply,
        session_id=prepared.session_id,
        contexts=prepared.contexts,
        messages=prepared.messages,
    )
