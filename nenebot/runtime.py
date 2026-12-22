"""Builds the services shared by the HTTP API and the Telegram adapter."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from nenebot.character import Character
from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient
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
                max_history=settings.session_max_history,
                ttl_seconds=settings.session_ttl_seconds,
            )
            store.ping()
            return store
        except Exception as exc:
            logger.warning("Redis unavailable (%s); using in-memory sessions.", exc)
    return InMemorySessionStore(max_history=settings.session_max_history)


def build_runtime_services(character: Character) -> RuntimeServices:
    """Create everything a server needs to run the character."""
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
