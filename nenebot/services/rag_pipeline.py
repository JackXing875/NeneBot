"""Finds the dialogue samples that best fit a message and builds the prompt with them."""

from __future__ import annotations

import logging
import time
from typing import Any

from nenebot.character import Character
from nenebot.core.config import settings
from nenebot.infrastructure.faiss_store import FaissVectorStore
from nenebot.locales import Language
from nenebot.services.embedding_svc import EmbeddingService
from nenebot.services.intents import IntentMatcher
from nenebot.services.prompt import build_messages

logger = logging.getLogger(__name__)

# Reranking adds these to the cosine similarity of a sample.
# For each intent of the user's message:
_SAME_INTENT = 0.09  # ... the sample's message has it too; again if its reply has it
_FITTING_REPLY = 0.14  # ... the sample's reply has one of the intent's reply keywords
# For the sample as a whole:
_OFF_TOPIC = -0.18  # it is about an `on_topic_only` intent the message does not have
_SHORT_REPLY = -0.08  # its reply has fewer than 8 characters: little to learn from


class RAGPipeline:
    """Retrieves samples for a character and turns them into an LLM prompt."""

    def __init__(
        self,
        character: Character,
        vector_store: FaissVectorStore,
        embedding_svc: EmbeddingService | None,
    ) -> None:
        self.character = character
        self.vector_store = vector_store
        self.embedding_svc = embedding_svc
        self.match_threshold: float = settings.match_threshold
        self.intents = IntentMatcher(character)

    def _rerank(self, query: str, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sort samples by similarity plus how well they suit the message's intents."""
        query_intents = self.intents.find(query)
        reranked = [
            {**sample, "rerank_score": round(self._score(query, query_intents, sample), 4)}
            for sample in samples
        ]
        return sorted(
            reranked, key=lambda s: (s["rerank_score"], s["similarity_score"]), reverse=True
        )

    def _score(self, query: str, query_intents: set[str], sample: dict[str, Any]) -> float:
        message, reply = sample["query_text"], sample["bot_response"]
        message_intents = self.intents.find(message)
        reply_intents = self.intents.find(reply)

        score = float(sample["similarity_score"])
        for intent in query_intents:
            score += _SAME_INTENT * ((intent in message_intents) + (intent in reply_intents))
            score += _FITTING_REPLY * self.intents.is_fitting_reply(intent, reply)
        if (message_intents | reply_intents) & (self.intents.on_topic_only - query_intents):
            score += _OFF_TOPIC

        if len(reply) < 8:
            score += _SHORT_REPLY
        return score

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Return the `top_k` samples that best fit the message.

        A wide pool of candidates is searched, matches above `MATCH_THRESHOLD` are
        preferred, and the rest is reranked. When nothing clears the threshold the
        closest samples are still used for tone; the prompt tells the model to ignore
        what they say if it is unrelated. Without samples this returns nothing.
        """
        if self.embedding_svc is None:
            return []
        started = time.perf_counter()
        query_embedding = self.embedding_svc.encode([query])[0]
        candidates = self.vector_store.search(query_embedding, top_k=max(top_k * 5, 12))
        close = [c for c in candidates if c["similarity_score"] >= self.match_threshold]
        samples = self._rerank(query, close or candidates)[:top_k]
        logger.info(
            "rag_retrieval_completed",
            extra={
                "query_length": len(query),
                "top_k": top_k,
                "retrieved_count": len(candidates),
                "filtered_count": len(close),
                "final_count": len(samples),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return samples

    def process_query(
        self,
        query: str,
        top_k: int,
        history: list[dict[str, str]],
        response_language: Language,
    ) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
        """Return the messages for the LLM and the samples they contain."""
        samples = self.retrieve(query, top_k)
        messages = build_messages(self.character, query, samples, history, response_language)
        return messages, samples
