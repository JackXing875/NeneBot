from __future__ import annotations

import json
from pathlib import Path

import pytest

from nenebot.infrastructure.faiss_store import INDEX_VERSION, FaissVectorStore


def unit(dimension: int, position: int) -> list[float]:
    vector = [0.0] * dimension
    vector[position] = 1.0
    return vector


def make_store(tmp_path: Path, **kwargs: bool) -> FaissVectorStore:
    return FaissVectorStore(4, str(tmp_path / "index.bin"), str(tmp_path / "meta.json"), **kwargs)


def test_search_returns_closest_records_with_cosine_scores(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.add(
        [unit(4, 0), unit(4, 1), [1.0, 1.0, 0.0, 0.0]],
        [{"query_text": "a"}, {"query_text": "b"}, {"query_text": "ab"}],
    )

    results = store.search(unit(4, 0), top_k=2)

    assert [r["query_text"] for r in results] == ["a", "ab"]
    assert results[0]["similarity_score"] == pytest.approx(1.0)
    assert results[1]["similarity_score"] == pytest.approx(0.7071, abs=1e-3)


def test_search_on_an_empty_store_returns_nothing(tmp_path: Path) -> None:
    assert make_store(tmp_path).search(unit(4, 0)) == []


def test_save_and_reload_round_trip(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.add([unit(4, 2)], [{"query_text": "saved", "bot_response": "ok"}])
    store.save()

    reloaded = make_store(tmp_path)

    assert reloaded.size == 1
    assert reloaded.search(unit(4, 2))[0]["bot_response"] == "ok"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["index.bin", "meta.json"]


def test_incompatible_metadata_is_ignored(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.add([unit(4, 0)], [{"query_text": "a"}])
    store.save()
    meta_path = tmp_path / "meta.json"

    meta_path.write_text(json.dumps({"version": "v1", "records": []}), encoding="utf-8")
    assert make_store(tmp_path).size == 0

    meta_path.write_text(json.dumps({"version": INDEX_VERSION, "records": []}), encoding="utf-8")
    assert make_store(tmp_path).size == 0  # vector count and records disagree


def test_load_existing_false_starts_empty(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.add([unit(4, 0)], [{"query_text": "a"}])
    store.save()

    assert make_store(tmp_path, load_existing=False).size == 0


def test_add_rejects_mismatched_lengths(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        make_store(tmp_path).add([unit(4, 0)], [])
