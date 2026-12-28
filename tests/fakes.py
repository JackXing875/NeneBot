"""Test doubles shared by the test modules."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

from nenebot.character import Character
from nenebot.infrastructure.faiss_store import FaissVectorStore
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages
from nenebot.services.rag_pipeline import RAGPipeline


class FakeLLMClient(BaseLLMClient):
    """Yields `chunks` (sleeping `delay` seconds before each), then raises `fail_with`."""

    provider_name = "fake"
    model_name = "fake-model"

    def __init__(
        self,
        chunks: list[str] | None = None,
        *,
        delay: float = 0.0,
        fail_with: BaseException | None = None,
    ) -> None:
        self.chunks = ["stub-", "reply"] if chunks is None else chunks
        self.delay = delay
        self.fail_with = fail_with
        self.calls: list[ChatMessages] = []

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        self.calls.append(messages)
        for chunk in self.chunks:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield chunk
        if self.fail_with is not None:
            raise self.fail_with


class FakeRAGPipeline(RAGPipeline):
    """Returns a fixed reference sample instead of searching an index."""

    def __init__(self, character: Character) -> None:
        super().__init__(character, FaissVectorStore(), None)

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        sample = {
            "query_text": "你喜欢吃什么？",
            "bot_response": "我喜欢拉面……",
            "similarity_score": 0.92,
        }
        return [sample][:top_k]


class FakeEmbeddingService:
    """Deterministic embeddings: one-hot on a hash of the text."""

    def __init__(self, dimension: int = 64) -> None:
        self.dimension = dimension

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimension
            vector[sum(text.encode()) % self.dimension] = 1.0
            vectors.append(vector)
        return vectors
