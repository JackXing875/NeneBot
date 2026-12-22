from __future__ import annotations

import pytest

from nenebot.locales import LOCALES
from nenebot.services.prompt import build_messages, build_system_prompt

SAMPLE = {"query_text": "今天有点累", "bot_response": "那就早点睡嘛。", "similarity_score": 0.91}


def test_messages_are_system_prompt_greeting_history_and_query(make_character) -> None:
    history = [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你来啦？"}]

    messages = build_messages(make_character(), "今天有点累", [SAMPLE], history, "zh")

    # Some models only accept turns that alternate and start with the user.
    assert [m["role"] for m in messages] == ["system", *["user", "assistant"] * 2, "user"]
    assert messages[2]["content"] == make_character().greeting
    assert messages[3:5] == history
    assert messages[5] == {"role": "user", "content": "今天有点累"}


def test_system_prompt_is_built_from_the_pack(make_character) -> None:
    character = make_character(
        short_name="小桃", user_name="前辈", rules=["不提转学前的事"], persona="怕生。"
    )

    prompt = build_system_prompt(character, [SAMPLE], "zh")

    assert prompt.startswith("你是桃桃。\n\n【行为约束】\n1. ")
    assert f"{len(LOCALES['zh'].rules) + 1}. 不提转学前的事" in prompt
    assert "只保留小桃的性格" in prompt
    assert prompt.index("怕生。") > prompt.index("【角色补充参考】")
    assert "前辈说「今天有点累」→ 小桃回「那就早点睡嘛。」" in prompt


def test_system_prompt_leaves_out_empty_sections(make_character) -> None:
    prompt = build_system_prompt(make_character(), [], "zh")

    assert "【角色补充参考】" not in prompt
    assert LOCALES["zh"].no_samples in prompt


def test_the_reply_language_can_differ_from_the_characters(make_character) -> None:
    system, *rest = build_messages(make_character(), "Hello", [], [], "en")

    assert "本轮请使用英文自然回复" in system["content"]
    assert rest == [{"role": "user", "content": "Hello"}]  # no greeting in Chinese


@pytest.mark.parametrize("language", list(LOCALES))
def test_every_language_has_a_complete_prompt(make_character, language) -> None:
    character = make_character(language=language, persona="Shy.", name="Momo")

    prompt = build_system_prompt(character, [SAMPLE], language)

    assert "Momo" in prompt.replace(character.card, "")
    assert "{" not in prompt  # every placeholder was filled in
    assert LOCALES[language].language_names[language] in prompt
