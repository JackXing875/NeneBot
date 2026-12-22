from __future__ import annotations

from pathlib import Path

import pytest

from nenebot.infrastructure.faiss_store import FaissVectorStore


def unit(position: int, dimension: int = 4) -> list[float]:
    vector = [0.0] * dimension
    vector[position] = 1.0
    return vector


@pytest.fixture
def store() -> FaissVectorStore:
    store = FaissVectorStore()
    store.add(
        [unit(0), unit(1), [1.0, 1.0, 0.0, 0.0]],
        [{"query_text": "a"}, {"query_text": "b"}, {"query_text": "ab"}],
    )
    return store


def test_search_returns_closest_records_with_cosine_scores(store: FaissVectorStore) -> None:
    results = store.search(unit(0), top_k=2)

    assert [r["query_text"] for r in results] == ["a", "ab"]
    assert results[0]["similarity_score"] == pytest.approx(1.0)
    assert results[1]["similarity_score"] == pytest.approx(0.7071, abs=1e-3)


def test_search_returns_at_most_what_there_is(store: FaissVectorStore) -> None:
    assert len(store.search(unit(0), top_k=10)) == 3
    assert FaissVectorStore().search(unit(0)) == []


def test_add_rejects_mismatched_lengths(store: FaissVectorStore) -> None:
    with pytest.raises(ValueError):
        store.add([unit(0)], [])


def test_save_and_load(store: FaissVectorStore, tmp_path: Path) -> None:
    directory = tmp_path / "new" / "index"
    store.save(directory, "v1")

    loaded = FaissVectorStore.load(directory, "v1")

    assert loaded is not None and loaded.size == 3
    assert loaded.search(unit(1), top_k=1)[0]["query_text"] == "b"
    assert sorted(p.name for p in directory.iterdir()) == ["index.faiss", "records.json"]


def test_load_ignores_a_missing_or_different_index(store: FaissVectorStore, tmp_path: Path) -> None:
    assert FaissVectorStore.load(tmp_path, "v1") is None

    store.save(tmp_path, "v1")
    assert FaissVectorStore.load(tmp_path, "v2") is None


def test_load_ignores_files_that_do_not_belong_together(
    store: FaissVectorStore, tmp_path: Path
) -> None:
    store.save(tmp_path / "a", "v1")
    store.add([unit(3)], [{"query_text": "d"}])
    store.save(tmp_path / "b", "v1")
    (tmp_path / "b" / "index.faiss").replace(tmp_path / "a" / "index.faiss")

    assert FaissVectorStore.load(tmp_path / "a", "v1") is None


@pytest.mark.parametrize("damaged", ["index.faiss", "records.json"])
@pytest.mark.parametrize("contents", ["", "{}", None])
def test_load_ignores_damaged_files(
    store: FaissVectorStore, tmp_path: Path, damaged: str, contents: str | None
) -> None:
    store.save(tmp_path, "v1")
    if contents is None:
        (tmp_path / damaged).unlink()
    else:
        (tmp_path / damaged).write_text(contents, encoding="utf-8")

    assert FaissVectorStore.load(tmp_path, "v1") is None
