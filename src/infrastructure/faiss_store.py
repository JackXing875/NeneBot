"""FAISS vector store with cosine similarity (IndexFlatIP over L2-normalized vectors).

On-disk format:
    faiss_index.bin      raw FAISS index
    knowledge_base.json  {"version": "v2-cosine", "records": [...]}
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Sequence

import faiss
import numpy as np

logger = logging.getLogger(__name__)

# Bump when the on-disk format changes; old indexes are then ignored and rebuilt.
INDEX_VERSION = "v2-cosine"
REBUILD_HINT = "Rebuild it with `python -m src.cli build-index`."


class FaissVectorStore:
    """In-memory FAISS index plus one metadata record per vector."""

    def __init__(
        self, dimension: int, index_path: str, meta_path: str, *, load_existing: bool = True
    ) -> None:
        self.dimension = dimension
        self.index_path = Path(index_path)
        self.meta_path = Path(meta_path)
        self.index: Any = faiss.IndexFlatIP(dimension)
        self.metadata: list[dict[str, Any]] = []
        if load_existing:
            self._load()

    @property
    def size(self) -> int:
        return int(self.index.ntotal)

    def _load(self) -> None:
        if not (self.index_path.exists() and self.meta_path.exists()):
            return

        stored = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if not isinstance(stored, dict) or stored.get("version") != INDEX_VERSION:
            logger.warning("Ignoring incompatible index %s. %s", self.meta_path, REBUILD_HINT)
            return

        index = faiss.read_index(str(self.index_path))
        records = stored.get("records", [])
        if index.ntotal != len(records) or index.d != self.dimension:
            logger.warning("Vector index and metadata do not match. %s", REBUILD_HINT)
            return

        self.index = index
        self.metadata = records
        logger.info("Loaded FAISS index with %d vectors.", self.size)

    def add(self, embeddings: Sequence[Sequence[float]], records: Sequence[dict[str, Any]]) -> None:
        """Add vectors and their metadata in memory; call `save()` to persist."""
        if len(embeddings) != len(records):
            raise ValueError("embeddings and records must have the same length.")
        if not records:
            return
        vectors = np.asarray(embeddings, dtype="float32")
        faiss.normalize_L2(vectors)  # unit norm: inner product == cosine similarity
        self.index.add(vectors)
        self.metadata.extend(dict(record) for record in records)

    def save(self) -> None:
        """Write index and metadata atomically (temp file + rename)."""
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.meta_path.parent.mkdir(parents=True, exist_ok=True)

        index_tmp = self.index_path.with_name(self.index_path.name + ".tmp")
        meta_tmp = self.meta_path.with_name(self.meta_path.name + ".tmp")
        faiss.write_index(self.index, str(index_tmp))
        meta_tmp.write_text(
            json.dumps({"version": INDEX_VERSION, "records": self.metadata}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(index_tmp, self.index_path)
        os.replace(meta_tmp, self.meta_path)

    def search(self, query_embedding: Sequence[float], top_k: int = 3) -> list[dict[str, Any]]:
        """Return up to `top_k` records, each with a `similarity_score` (cosine)."""
        if self.size == 0:
            return []

        query = np.asarray([query_embedding], dtype="float32")
        faiss.normalize_L2(query)
        scores, indices = self.index.search(query, min(top_k, self.size))

        results = []
        for score, idx in zip(scores[0], indices[0], strict=True):
            if 0 <= idx < len(self.metadata):
                results.append({**self.metadata[idx], "similarity_score": float(score)})
        return results
