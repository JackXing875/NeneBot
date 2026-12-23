"""Builds the services shared by the HTTP API and the Telegram adapter."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from nenebot.character import Character
from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient, estimate_tokens
from nenebot.services.prompt import build_system_prompt
from nenebot.services.rag_pipeline import RAGPipeline
from nenebot.services.sample_index import open_index
from nenebot.services.session_store import InMemorySessionStore, SessionStore

logger = logging.getLogger(__name__)


@dataclass
class RuntimeServices:
    rag_pipeline: RAGPipeline
    llm_client: BaseLLMClient
    session_store: SessionStore

    @property
    def character(self) -> Character:
        return self.rag_pipeline.character


def create_rag_pipeline(character: Character) -> RAGPipeline:
    """Open the character's index, building it when needed."""
    vector_store, embedding_svc = open_index(character)
    return RAGPipeline(character, vector_store, embedding_svc)


def create_llm_client() -> BaseLLMClient:
    """Return the client for `LLM_PROVIDER`."""
    if settings.llm_provider == "claude":
        from nenebot.infrastructure.llm_claude import ClaudeClient

        return ClaudeClient()
    if settings.llm_provider in ("deepseek", "openai"):
        from nenebot.infrastructure.llm_openai_compat import OpenAICompatClient

        return OpenAICompatClient()
    from nenebot.infrastructure.llm_ollama import OllamaClient

    return OllamaClient()


def create_session_store(character: Character) -> SessionStore:
    """Return the `SESSION_BACKEND` store; falls back to memory if Redis is unreachable."""
    if settings.session_backend.lower() == "redis":
        from nenebot.services.session_store_redis import RedisSessionStore

        try:
            store = RedisSessionStore(
                settings.redis_url,
                character.id,
                ttl_seconds=settings.session_ttl_seconds,
            )
            store.ping()
            return store
        except Exception as exc:
            logger.warning("Redis unavailable (%s); using in-memory sessions.", exc)
    return InMemorySessionStore()


def build_runtime_services(character: Character) -> RuntimeServices:
    """Create everything a server needs to run the character."""
    card_tokens = estimate_tokens([{"role": "system", "content": build_system_prompt(character)}])
    if settings.context_tokens - settings.reply_tokens - card_tokens < 1000:  # ten exchanges
        logger.warning(
            "Card, rules and persona take about %d of %d tokens (LLM_CONTEXT_TOKENS), so the "
            "character will remember little of a conversation. Shorten them or raise the limit.",
            card_tokens,
            settings.context_tokens,
        )
    services = RuntimeServices(
        rag_pipeline=create_rag_pipeline(character),
        llm_client=create_llm_client(),
        session_store=create_session_store(character),
    )
    logger.info(
        "services_ready",
        extra={
            "character": character.id,
            "llm_provider": services.llm_client.provider_name,
            "llm_model": services.llm_client.model_name,
            "session_backend": services.session_store.backend_name,
            "index_vectors": services.rag_pipeline.vector_store.size,
        },
    )
    return services
