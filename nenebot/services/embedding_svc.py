"""Sentence embeddings for retrieval (sentence-transformers)."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Loads the embedding model once; picks CUDA automatically when available."""

    def __init__(self, model_name: str) -> None:
        # Imported here: it pulls in PyTorch, which card-only mode never needs.
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model: %s", model_name)
        try:
            self.model = SentenceTransformer(model_name)
        except Exception as exc:
            # Offline machines: fall back to the local Hugging Face cache.
            logger.warning("Model download failed (%s); retrying from local cache only.", exc)
            self.model = SentenceTransformer(model_name, local_files_only=True)

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Return one unit-normalized vector per text."""
        if not texts:
            return []
        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        result: list[list[float]] = embeddings.tolist()
        return result
