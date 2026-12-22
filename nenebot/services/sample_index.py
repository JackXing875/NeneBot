"""Loads a character's dialogue samples and keeps their vector index up to date."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path

from nenebot.character import Character, CharacterError
from nenebot.core.config import settings
from nenebot.infrastructure.faiss_store import FaissVectorStore
from nenebot.services.embedding_svc import EmbeddingService

logger = logging.getLogger(__name__)

_EMBED_CHUNK = 1024


def load_samples(character: Character) -> list[tuple[str, str]]:
    """Return the pack's (user message, character reply) pairs, minus `exclude_samples`."""
    path = character.samples_path
    if not path.is_file():
        return []
    pairs: list[tuple[str, str]] = []
    excluded = 0
    with path.open(encoding="utf-8-sig") as lines:
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            user, reply = _parse_sample(line, f"{path}, line {number}")
            if any(pattern.search(f"{user}\n{reply}") for pattern in character.exclude_samples):
                excluded += 1
            else:
                pairs.append((user, reply))
    logger.info("Loaded %d dialogue samples (%d excluded).", len(pairs), excluded)
    return pairs


def _parse_sample(line: str, where: str) -> tuple[str, str]:
    try:
        content = {m["role"]: m["content"].strip() for m in json.loads(line)["messages"]}
        if not content["user"] or not content["assistant"]:
            raise ValueError("a message is empty")
        return content["user"], content["assistant"]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CharacterError(
            f"{where} is not a sample. Expected one JSON object per line: "
            '{"messages": [{"role": "user", "content": "..."}, '
            '{"role": "assistant", "content": "..."}]}'
        ) from exc


def embedding_model(character: Character) -> str:
    """Return `EMBEDDING_MODEL_NAME`, or else the one for the character's language."""
    return settings.embedding_model_name or character.locale.embedding_model


def _index_dir(character: Character) -> Path:
    return Path(settings.vector_store_dir) / character.id


def _fingerprint(character: Character, pairs: list[tuple[str, str]]) -> str:
    """Identify what an index was built from: the samples and the embedding model."""
    content = json.dumps([embedding_model(character), pairs], ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()


def build_index(
    character: Character, pairs: list[tuple[str, str]], embedding_svc: EmbeddingService
) -> FaissVectorStore:
    """Embed the samples and save the index, replacing an existing one."""
    store = FaissVectorStore()
    for start in range(0, len(pairs), _EMBED_CHUNK):
        chunk = pairs[start : start + _EMBED_CHUNK]
        embeddings = embedding_svc.encode([user for user, _ in chunk], batch_size=64)
        store.add(
            embeddings, [{"query_text": user, "bot_response": reply} for user, reply in chunk]
        )
        logger.info("Embedded %d/%d samples", store.size, len(pairs))
    store.save(_index_dir(character), _fingerprint(character, pairs))
    return store


def open_index(
    character: Character, embedding_factory: Callable[[str], EmbeddingService] = EmbeddingService
) -> tuple[FaissVectorStore, EmbeddingService | None]:
    """Load the character's index, rebuilding it when the samples or the model changed.

    Also returns the embedding model needed to search it. Without samples there is
    nothing to search: the model is not loaded (None) and replies rely on the
    character card alone.
    """
    pairs = load_samples(character)
    if not pairs:
        logger.warning(
            "No dialogue samples in %s: replying from the character card alone. "
            "See docs/characters.md to add some.",
            character.samples_path,
        )
        return FaissVectorStore(), None
    embedding_svc = embedding_factory(embedding_model(character))
    store = FaissVectorStore.load(_index_dir(character), _fingerprint(character, pairs))
    if store is None:
        logger.info("Building the vector index; this can take a minute or two.")
        store = build_index(character, pairs, embedding_svc)
    return store, embedding_svc
