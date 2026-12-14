"""Builds the services shared by the HTTP API and the Telegram adapter."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.core.config import settings
from src.infrastructure.faiss_store import FaissVectorStore
from src.infrastructure.llm_base import BaseLLMClient
from src.services.embedding_svc import EmbeddingService
from src.services.knowledge import load_or_build_index
from src.services.rag_pipeline import RAGPipeline
from src.services.session_store import InMemorySessionStore, SessionStore

logger = logging.getLogger(__name__)


@dataclass
class RuntimeServices:
    vector_store: FaissVectorStore
    rag_pipeline: RAGPipeline
    llm_client: BaseLLMClient
    session_store: SessionStore


def create_llm_client() -> BaseLLMClient:
    """Return the client for `LLM_PROVIDER`."""
    if settings.llm_provider == "claude":
        from src.infrastructure.llm_claude import ClaudeClient

        return ClaudeClient()
    if settings.llm_provider in ("deepseek", "openai"):
        from src.infrastructure.llm_openai_compat import OpenAICompatClient

        return OpenAICompatClient()
    from src.infrastructure.llm_ollama import OllamaClient

    return OllamaClient()


def create_session_store() -> SessionStore:
    """Return the `SESSION_BACKEND` store; falls back to memory if Redis is unreachable."""
    if settings.session_backend.lower() == "redis":
        from src.services.session_store_redis import RedisSessionStore

        try:
            store = RedisSessionStore(
                settings.redis_url,
                max_history=settings.session_max_history,
                ttl_seconds=settings.session_ttl_seconds,
            )
            store.ping()
            return store
        except Exception as exc:
            logger.warning("Redis unavailable (%s); using in-memory sessions.", exc)
    return InMemorySessionStore(max_history=settings.session_max_history)


def build_runtime_services() -> RuntimeServices:
    """Load the embedding model and index (building it on first run) and the clients."""
    embedding_svc = EmbeddingService()
    vector_store = load_or_build_index(embedding_svc)
    services = RuntimeServices(
        vector_store=vector_store,
        rag_pipeline=RAGPipeline(vector_store=vector_store, embedding_svc=embedding_svc),
        llm_client=create_llm_client(),
        session_store=create_session_store(),
    )
    logger.info(
        "services_ready",
        extra={
            "llm_provider": services.llm_client.provider_name,
            "llm_model": services.llm_client.model_name,
            "session_backend": services.session_store.backend_name,
            "index_vectors": vector_store.size,
        },
    )
    return services
