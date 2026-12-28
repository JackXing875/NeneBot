from __future__ import annotations

import asyncio
from itertools import pairwise

import pytest

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import estimate_tokens
from nenebot.services.chat_orchestrator import generate_chat_turn
from nenebot.services.session_store import InMemorySessionStore
from tests.fakes import FakeLLMClient, FakeRAGPipeline


@pytest.fixture
def chat(make_character):
    """Return a function that sends messages in one session and returns the prompts."""

    def send(*queries: str, **character_fields) -> list[list[dict[str, str]]]:
        rag = FakeRAGPipeline(make_character(**character_fields))
        llm, sessions = FakeLLMClient(), InMemorySessionStore()
        for query in queries:
            asyncio.run(
                generate_chat_turn(
                    query=query, session_id="s", top_k=3, rag=rag, llm=llm, sessions=sessions
                )
            )
        return llm.calls

    return send


def test_a_conversation_starts_with_the_greeting(chat) -> None:
    first, second = chat("你好", "晚安", greeting="你来啦？")

    # Some models only accept turns that alternate and start with the user.
    assert [m["role"] for m in first] == ["system", "user", "assistant", "user"]
    assert first[2]["content"] == "你来啦？"
    assert str(second).count("你来啦？") == 1


def test_the_greeting_is_left_out_of_a_conversation_in_another_language(chat) -> None:
    prompts = chat("Hello, how are you?", "你好", greeting="你来啦？")

    assert [m["role"] for m in prompts[0]] == ["system", "user"]
    assert "你来啦？" not in str(prompts)


def test_only_the_end_of_the_prompt_changes_from_turn_to_turn(chat) -> None:
    """A change of the language does not make the LLM read the conversation again either."""
    prompts = chat("你好", "How are you?", "请用日语回复", "晚安", "Good night", persona="怕生。")

    for before, after in pairwise(prompts):
        assert after[: len(before) - 1] == before[:-1]


def test_an_unclear_message_is_answered_in_the_language_of_the_conversation(chat) -> None:
    prompts = chat("Hello, how are you?", "ok")

    assert prompts[1][-1]["content"].endswith("Reply in English.")


def test_what_no_longer_fits_is_forgotten_many_exchanges_at_once(chat, monkeypatch) -> None:
    """Each time, the LLM has to read the whole conversation again."""
    monkeypatch.setattr(settings, "llm_context_tokens", 3000)

    prompts = chat(*(f"第{n}句" for n in range(300)))

    assert max(map(estimate_tokens, prompts)) <= 3000 - settings.reply_tokens
    assert 5 < sum(before[1] != after[1] for before, after in pairwise(prompts)) < 20


def test_the_end_of_a_long_text_is_remembered(chat, monkeypatch) -> None:
    """It seldom changes, either."""
    monkeypatch.setattr(settings, "llm_context_tokens", 3000)

    _, *prompts = chat("长" * 3000 + "完。", *(f"第{n}句" for n in range(50)))

    assert all(prompt[1]["content"].endswith("长完。") for prompt in prompts)
    assert sum(before[1] != after[1] for before, after in pairwise(prompts)) < 5
