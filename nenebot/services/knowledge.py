"""Build the retrieval index from the dialogue dataset (`DATA_PATH`, ChatML JSONL)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nenebot.core.config import settings
from nenebot.infrastructure.faiss_store import FaissVectorStore
from nenebot.services.embedding_svc import EmbeddingService
from nenebot.services.nene_tagging import infer_tags, should_exclude_from_retrieval

logger = logging.getLogger(__name__)

_EMBED_CHUNK = 1024


def load_dialogue_pairs(path: str | Path) -> tuple[list[tuple[str, str]], int]:
    """Read (user, assistant) pairs; returns the pairs and how many were skipped as noise."""
    pairs: list[tuple[str, str]] = []
    skipped = 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            user_text = bot_text = ""
            for message in json.loads(line).get("messages", []):
                if message.get("role") == "user":
                    user_text = str(message.get("content") or "")
                elif message.get("role") == "assistant":
                    bot_text = str(message.get("content") or "")
            if not (user_text and bot_text):
                continue
            if should_exclude_from_retrieval(user_text, bot_text):
                skipped += 1
                continue
            pairs.append((user_text, bot_text))
    return pairs, skipped


def _record(user_text: str, bot_text: str) -> dict[str, Any]:
    return {
        "query_text": user_text,
        "bot_response": bot_text,
        "query_tags": infer_tags(user_text),
        "response_tags": infer_tags(bot_text),
    }


def build_index(embedding_svc: EmbeddingService | None = None) -> FaissVectorStore:
    """Embed every dialogue pair and replace the index on disk."""
    pairs, skipped = load_dialogue_pairs(settings.data_path)
    if not pairs:
        raise RuntimeError(f"No usable dialogue pairs found in {settings.data_path}.")

    embedder = embedding_svc or EmbeddingService()
    store = FaissVectorStore(
        settings.vector_dim,
        settings.vector_index_path,
        settings.knowledge_meta_path,
        load_existing=False,
    )
    logger.info("Indexing %d dialogue pairs (%d skipped as noise)...", len(pairs), skipped)
    for start in range(0, len(pairs), _EMBED_CHUNK):
        chunk = pairs[start : start + _EMBED_CHUNK]
        embeddings = embedder.encode([user for user, _ in chunk], batch_size=64)
        store.add(embeddings, [_record(user, bot) for user, bot in chunk])
        logger.info("Embedded %d/%d", store.size, len(pairs))
    store.save()
    logger.info("Vector index saved to %s (%d vectors).", store.index_path, store.size)
    return store


def load_or_build_index(
    embedding_factory: Callable[[], EmbeddingService] = EmbeddingService,
) -> tuple[FaissVectorStore, EmbeddingService | None]:
    """Load the index, building it first when it is missing or incompatible.

    Also returns the embedding model needed to search it. With no index and no
    dataset there is nothing to search: the model is not loaded (None) and
    replies rely on the character card alone.
    """
    store = FaissVectorStore(
        settings.vector_dim, settings.vector_index_path, settings.knowledge_meta_path
    )
    if store.size:
        return store, embedding_factory()
    if not Path(settings.data_path).exists():
        logger.warning(
            "No dataset at %s: replying from the character card alone. "
            "See data/README.md to add dialogue samples.",
            settings.data_path,
        )
        return store, None
    logger.info("Building the vector index (the first run takes a minute or two).")
    embedding_svc = embedding_factory()
    return build_index(embedding_svc), embedding_svc
