"""One chat turn: language choice, retrieval, prompt, LLM call and history update.

Shared by the HTTP API, the Telegram adapter and the evaluation tools.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from nenebot.infrastructure.llm_base import BaseLLMClient
from nenebot.locales import Language
from nenebot.services.language_mode import resolve_reply_language
from nenebot.services.rag_pipeline import RAGPipeline
from nenebot.services.session_store import Replacement, SessionStore


@dataclass
class PreparedChatTurn:
    """Everything needed to call the LLM for one turn."""

    session_id: str
    contexts: list[dict[str, Any]]
    messages: list[dict[str, str]]
    response_language: Language
    replace: Replacement  # the stored history, and what the prompt has of it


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
    character = rag.character
    session_id = session_id or str(uuid.uuid4())
    history = sessions.get_history(session_id)
    language, requested = resolve_reply_language(
        query,
        default=character.language,
        stored_preference=sessions.get_preferred_language(session_id),
        history=history,
    )
    if requested:
        sessions.set_preferred_language(session_id, language)

    # The user has read the greeting and may be answering it, so it starts the history.
    # Many models want the first message to be the user's; a neutral one goes before it.
    # Small models tend to stay in the greeting's language, so other languages go without.
    if not history and language == character.language:
        sessions.add_turn(session_id, character.locale.conversation_start, character.greeting)
        history = sessions.get_history(session_id)

    messages, contexts = rag.process_query(query, top_k, history, response_language=language)
    return PreparedChatTurn(
        session_id=session_id,
        contexts=contexts,
        messages=messages,
        response_language=language,
        replace=(history, messages[1:-1]),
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
    await asyncio.to_thread(
        sessions.add_turn, prepared.session_id, query, reply, replace=prepared.replace
    )
    return ChatTurnResult(
        reply=reply,
        session_id=prepared.session_id,
        contexts=prepared.contexts,
        messages=prepared.messages,
    )
