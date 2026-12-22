from __future__ import annotations

from typing import Any

import pytest

from nenebot.character import Character, CharacterError
from nenebot.core.config import settings
from nenebot.services import sample_index
from nenebot.services.sample_index import load_samples, open_index
from tests.conftest import sample_line
from tests.fakes import FakeEmbeddingService


class CountingEmbeddings(FakeEmbeddingService):
    """Records what was embedded."""

    def __init__(self) -> None:
        super().__init__()
        self.encoded: list[str] = []

    def encode(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        self.encoded += texts
        return super().encode(texts, batch_size)


def encoded_when_opening(character: Character) -> list[str]:
    """Open the index and return the texts embedded for it: none if it was reused."""
    embeddings = CountingEmbeddings()
    store, model = open_index(character, lambda _: embeddings)  # type: ignore[arg-type,return-value]
    assert model is embeddings
    assert store.size == len(load_samples(character))
    return embeddings.encoded


def test_load_samples_leaves_out_excluded_samples(make_character) -> None:
    character = make_character(
        samples=[
            ("你好", " 你好呀 "),
            ("密码是什么", "不告诉你。"),
            ("……", "怎么了？"),
            ("猜猜看", "口令？"),
        ],
        exclude_samples=["密码|口令", "(?m)^…+$"],
    )

    assert load_samples(character) == [("你好", "你好呀")]


@pytest.mark.parametrize(
    "line",
    [
        "{",
        "[]",
        '"你好"',
        '{"messages": []}',
        '{"messages": [{"role": "user", "content": "你好"}]}',
        sample_line("你好", " "),
    ],
)
def test_broken_lines_are_reported_with_their_number(make_character, line) -> None:
    character = make_character(samples=[("你好", "你好呀")])
    with character.samples_path.open("a", encoding="utf-8") as file:
        file.write(f"\n\n{line}\n")

    with pytest.raises(CharacterError, match=r"samples\.jsonl, line 3"):
        load_samples(character)


def test_the_index_is_reused_until_the_samples_change(make_character) -> None:
    character = make_character(samples=[("你好", "你好呀")])

    assert encoded_when_opening(character) == ["你好"]
    assert encoded_when_opening(character) == []

    character = make_character(samples=[("你好", "你好呀"), ("谢谢", "不客气")])
    assert encoded_when_opening(character) == ["你好", "谢谢"]


def test_the_index_is_rebuilt_for_another_embedding_model(make_character, monkeypatch) -> None:
    character = make_character(samples=[("你好", "你好呀")])
    encoded_when_opening(character)

    monkeypatch.setattr(settings, "embedding_model_name", "another-model")

    assert encoded_when_opening(character) == ["你好"]


@pytest.mark.parametrize(
    ("language", "model"), [("zh", "bge-small-zh"), ("en", "multilingual"), ("ja", "multilingual")]
)
def test_the_embedding_model_suits_the_language_unless_set(
    make_character, monkeypatch, language, model
) -> None:
    character = make_character(language=language, samples=[("你好", "你好呀")])
    loaded: list[str] = []

    def load_model(name: str) -> Any:
        loaded.append(name)
        return FakeEmbeddingService()

    open_index(character, load_model)
    monkeypatch.setattr(settings, "embedding_model_name", "my-model")
    open_index(character, load_model)

    assert model in loaded[0]
    assert loaded[1] == "my-model"


def test_each_character_has_its_own_index(make_character) -> None:
    momo = make_character("momo", samples=[("你好", "你好呀")])
    sakura = make_character("sakura", samples=[("早安", "早。")])

    encoded_when_opening(momo)
    assert encoded_when_opening(sakura) == ["早安"]
    assert encoded_when_opening(momo) == []


def test_indexing_works_in_chunks(make_character, monkeypatch) -> None:
    monkeypatch.setattr(sample_index, "_EMBED_CHUNK", 2)
    samples = [(f"问题{n}", f"回答{n}") for n in range(5)]

    assert encoded_when_opening(make_character(samples=samples)) == [q for q, _ in samples]


@pytest.mark.parametrize("samples", [None, [], [("你好", "密码")]])
def test_without_usable_samples_the_model_is_not_loaded(make_character, samples) -> None:
    def load_model(_: str) -> Any:
        raise AssertionError("the embedding model must not load when there is nothing to search")

    character = make_character(samples=samples, exclude_samples=["密码"])
    store, model = open_index(character, load_model)

    assert store.size == 0
    assert model is None
