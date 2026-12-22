"""FAISS vector store with cosine similarity (IndexFlatIP over L2-normalized vectors).

On disk, an index is a directory with two files:
    index.faiss   raw FAISS index
    records.json  {"version": ..., "fingerprint": "...", "records": [...]}
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import faiss
import numpy as np

logger = logging.getLogger(__name__)

# Bump when the on-disk format changes; older indexes are then rebuilt.
FORMAT_VERSION = 3


class FaissVectorStore:
    """In-memory FAISS index plus one metadata record per vector."""

    def __init__(self) -> None:
        self.index: Any = None  # created by the first add(), which knows the dimension
        self.records: list[dict[str, Any]] = []

    @property
    def size(self) -> int:
        return len(self.records)

    @classmethod
    def load(cls, directory: Path, fingerprint: str) -> FaissVectorStore | None:
        """Return the saved index, or None unless it has this fingerprint."""
        try:
            saved = json.loads((directory / "records.json").read_text(encoding="utf-8"))
            if (saved["version"], saved["fingerprint"]) != (FORMAT_VERSION, fingerprint):
                return None
            store = cls()
            store.index = faiss.read_index(str(directory / "index.faiss"))
            store.records = saved["records"]
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            logger.warning("Ignoring the unreadable index in %s: %s", directory, exc)
            return None
        if store.index.ntotal != len(store.records):
            logger.warning("Ignoring the index in %s: its files do not match.", directory)
            return None
        logger.info("Loaded the vector index: %d vectors.", store.size)
        return store

    def save(self, directory: Path, fingerprint: str) -> None:
        """Write the index; each file is replaced atomically."""
        directory.mkdir(parents=True, exist_ok=True)
        index_tmp = directory / "index.faiss.tmp"
        records_tmp = directory / "records.json.tmp"
        faiss.write_index(self.index, str(index_tmp))
        records_tmp.write_text(
            json.dumps(
                {"version": FORMAT_VERSION, "fingerprint": fingerprint, "records": self.records},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(index_tmp, directory / "index.faiss")
        os.replace(records_tmp, directory / "records.json")

    def add(self, embeddings: Sequence[Sequence[float]], records: Sequence[dict[str, Any]]) -> None:
        """Add vectors and their records in memory; call `save()` to persist."""
        if len(embeddings) != len(records):
            raise ValueError("embeddings and records must have the same length.")
        if not records:
            return
        vectors = np.asarray(embeddings, dtype="float32")
        faiss.normalize_L2(vectors)  # unit norm: inner product == cosine similarity
        if self.index is None:
            self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)
        self.records.extend(dict(record) for record in records)

    def search(self, query_embedding: Sequence[float], top_k: int = 3) -> list[dict[str, Any]]:
        """Return up to `top_k` records, each with a `similarity_score` (cosine)."""
        if self.size == 0:
            return []
        query = np.asarray([query_embedding], dtype="float32")
        faiss.normalize_L2(query)
        scores, indices = self.index.search(query, min(top_k, self.size))
        return [
            {**self.records[index], "similarity_score": float(score)}
            for score, index in zip(scores[0], indices[0], strict=True)
        ]
