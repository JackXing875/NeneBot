from __future__ import annotations

import pytest

from nenebot.locales import LOCALES
from nenebot.services.prompt import build_messages, build_system_prompt

SAMPLE = {"query_text": "今天有点累", "bot_response": "那就早点睡嘛。", "similarity_score": 0.91}


def test_messages_are_system_prompt_greeting_history_and_query(make_character) -> None:
    character = make_character(short_name="小桃", user_name="前辈")
    history = [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你来啦？"}]

    messages = build_messages(character, "好困", [SAMPLE], history, "zh")

    # Some models only accept turns that alternate and start with the user.
    assert [m["role"] for m in messages] == ["system", *["user", "assistant"] * 2, "user"]
    assert messages[2]["content"] == character.greeting
    assert messages[3:5] == history
    assert messages[5]["content"] == (
        "【参考样本】\n"
        "样本1（相似度 0.91）：前辈说「今天有点累」→ 小桃回「那就早点睡嘛。」\n\n"
        "【用户消息】\n好困"
    )


def test_the_next_turn_repeats_everything_before_the_last_message(make_character) -> None:
    character = make_character()

    first = build_messages(character, "好困", [SAMPLE], [], "zh")
    history = [{"role": "user", "content": "好困"}, {"role": "assistant", "content": "睡吧。"}]
    second = build_messages(character, "晚安", [], history, "zh")

    assert second[: len(first) - 1] == first[:-1]


def test_system_prompt_is_built_from_the_pack(make_character) -> None:
    character = make_character(short_name="小桃", rules=["不提转学前的事"], persona="怕生。")

    prompt = build_system_prompt(character)

    assert prompt.startswith("你是桃桃。\n\n【行为约束】\n1. ")
    assert f"{len(LOCALES['zh'].rules) + 1}. 不提转学前的事" in prompt
    assert "只保留小桃的性格" in prompt
    assert prompt.index("怕生。") > prompt.index("【角色补充参考】")


def test_empty_sections_are_left_out(make_character) -> None:
    messages = build_messages(make_character(), "你好", [], [], "zh")

    assert "【角色补充参考】" not in messages[0]["content"]
    assert messages[-1]["content"] == "【用户消息】\n你好"


@pytest.mark.parametrize(
    ("query", "language", "ending"),
    [
        ("Hello, how are you?", "en", "这一轮只能用英文回复。Reply in English."),
        ("你好吗", "en", "这一轮只能用英文回复。Reply in English."),
        ("Hello, how are you?", "zh", "【回复语言】\n请用中文回复。"),
        ("ok", "zh", "【用户消息】\nok"),  # nothing to clarify
    ],
)
def test_the_reply_language_is_stated_when_it_is_not_obvious(
    make_character, query, language, ending
) -> None:
    content = build_messages(make_character(), query, [SAMPLE], [], language)[-1]["content"]

    assert content.endswith(ending)  # small models follow what comes last


def test_the_greeting_is_left_out_of_replies_in_another_language(make_character) -> None:
    messages = build_messages(make_character(), "Hello, how are you?", [], [], "en")

    assert [m["role"] for m in messages] == ["system", "user"]


@pytest.mark.parametrize("language", list(LOCALES))
def test_every_language_has_a_complete_prompt(make_character, language) -> None:
    character = make_character(language=language, persona="Shy.", name="Momo")
    system = build_system_prompt(character)
    assert "Momo" in system.replace(character.card, "")

    for reply_language in LOCALES:
        messages = build_messages(character, "?", [SAMPLE], [], reply_language)
        assert "{" not in str([m["content"] for m in messages])  # no placeholder is left
        if reply_language != language:
            assert LOCALES[language].language_names[reply_language] in messages[-1]["content"]
