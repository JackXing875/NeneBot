from __future__ import annotations

import json
from pathlib import Path

import pytest

from nenebot.core.config import settings
from nenebot.services import knowledge
from tests.fakes import FakeEmbeddingService


def write_dataset(path: Path, pairs: list[tuple[str, str]]) -> None:
    lines = [
        json.dumps(
            {
                "messages": [
                    {"role": "system", "content": "x"},
                    {"role": "user", "content": user},
                    {"role": "assistant", "content": bot},
                ]
            },
            ensure_ascii=False,
        )
        for user, bot in pairs
    ]
    path.write_text("\n".join(lines) + "\n\n", encoding="utf-8")


@pytest.fixture
def paths(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(settings, "data_path", str(tmp_path / "train.jsonl"))
    monkeypatch.setattr(settings, "vector_index_path", str(tmp_path / "store" / "index.bin"))
    monkeypatch.setattr(settings, "knowledge_meta_path", str(tmp_path / "store" / "meta.json"))
    return tmp_path


def test_load_dialogue_pairs_skips_incomplete_and_noisy_pairs(tmp_path: Path) -> None:
    dataset = tmp_path / "train.jsonl"
    write_dataset(dataset, [("你好", "你好呀"), ("只有问题", ""), ("嗯？", "……")])

    pairs, skipped = knowledge.load_dialogue_pairs(dataset)

    assert pairs == [("你好", "你好呀")]
    assert skipped == 1  # "……" carries no signal


def test_build_index_writes_a_searchable_index(paths: Path) -> None:
    write_dataset(paths / "train.jsonl", [("你好", "你好呀"), ("谢谢你", "不客气")])
    embedder = FakeEmbeddingService(settings.vector_dim)

    store = knowledge.build_index(embedder)  # type: ignore[arg-type]

    assert store.size == 2
    best = store.search(embedder.encode(["谢谢你"])[0], top_k=1)[0]
    assert best["bot_response"] == "不客气"
    assert "query_tags" in best and "response_tags" in best
    assert Path(settings.vector_index_path).exists()


def test_load_or_build_index_builds_once(paths: Path, monkeypatch) -> None:
    write_dataset(paths / "train.jsonl", [("你好", "你好呀")])
    embedder = FakeEmbeddingService(settings.vector_dim)
    builds: list[int] = []
    real_build = knowledge.build_index
    monkeypatch.setattr(knowledge, "build_index", lambda svc: builds.append(1) or real_build(svc))

    for _ in range(2):
        store, model = knowledge.load_or_build_index(lambda: embedder)  # type: ignore[arg-type,return-value]
        assert store.size == 1
        assert model is embedder
    assert builds == [1]


def test_load_or_build_index_without_dataset_skips_the_model(paths: Path) -> None:
    def load_model() -> FakeEmbeddingService:
        raise AssertionError("the embedding model must not load when there is nothing to search")

    store, model = knowledge.load_or_build_index(load_model)  # type: ignore[arg-type]

    assert store.size == 0
    assert model is None


def test_build_index_rejects_an_empty_dataset(paths: Path) -> None:
    (paths / "train.jsonl").write_text("", encoding="utf-8")

    with pytest.raises(RuntimeError):
        knowledge.build_index(FakeEmbeddingService())  # type: ignore[arg-type]
