from __future__ import annotations

import pytest

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import estimate_tokens
from nenebot.locales import LOCALES
from nenebot.services.prompt import build_messages, build_system_prompt, keep_newest

SAMPLE = {"query_text": "今天有点累", "bot_response": "那就早点睡嘛。", "similarity_score": 0.91}


def conversation(turns: int, reply: str = "嗯，我在听。") -> list[dict[str, str]]:
    history = []
    for n in range(turns):
        history += [
            {"role": "user", "content": f"第{n}句"},
            {"role": "assistant", "content": reply},
        ]
    return history


def test_messages_are_system_prompt_history_and_query(make_character) -> None:
    character = make_character(short_name="小桃", user_name="前辈")
    history = [{"role": "user", "content": "你好"}, {"role": "assistant", "content": "你来啦？"}]

    messages = build_messages(character, "好困", [SAMPLE], history, "zh")

    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert messages[1:3] == history
    assert messages[3]["content"] == (
        "【参考样本】\n"
        "样本1（相似度 0.91）：前辈说「今天有点累」→ 小桃回「那就早点睡嘛。」\n\n"
        "【用户消息】\n好困"
    )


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


def test_a_conversation_that_fits_is_kept_whole() -> None:
    history = conversation(30)

    assert keep_newest(history, estimate_tokens(history)) == history


@pytest.mark.parametrize("reply", ["嗯。", "嗯，我在听。" * 30])
def test_the_newest_exchanges_that_fit_are_kept(reply) -> None:
    history = conversation(100, reply)

    kept = keep_newest(history, 1000)

    assert 500 < estimate_tokens(kept) <= 750  # the next exchanges fit, too
    assert kept == history[-len(kept) :]
    assert kept[0]["role"] == "user"


@pytest.mark.parametrize("later", [0, 10])
@pytest.mark.parametrize(
    ("message", "reply"),
    [("讲个故事", "长" * 3000), ("长" * 3000, "嗯。"), ("长" * 3000, "长" * 3000)],
)
def test_the_end_of_a_long_text_is_kept_while_there_is_room(message, reply, later) -> None:
    exchange = [
        {"role": "user", "content": message + "吗？\n"},
        {"role": "assistant", "content": reply + "完。"},
    ]

    kept = keep_newest([*conversation(5), *exchange, *conversation(later)], 1000)

    assert 730 < estimate_tokens(kept) <= 750
    assert [m["role"] for m in kept[:2]] == ["user", "assistant"]
    assert kept[0]["content"].endswith("吗？") and kept[1]["content"].endswith("完。")
    assert kept[2:] == conversation(later)


@pytest.mark.parametrize("reply", ["嗯。", "长" * 3000])
def test_no_room_is_too_small(reply) -> None:
    for room in range(-10, 300):
        assert estimate_tokens(keep_newest(conversation(20, reply), room)) <= max(room, 0)


def test_the_prompt_leaves_room_for_the_reply(make_character, monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_context_tokens", 4000)

    messages = build_messages(make_character(), "晚" * 2500, [SAMPLE], conversation(200), "zh")

    assert 2000 < estimate_tokens(messages) <= 3000
    assert messages[-2]["content"] == "嗯，我在听。"  # the last reply


@pytest.mark.parametrize("exchanges", [0, 5])
def test_a_card_longer_than_the_context_leaves_no_room_for_the_history(
    make_character, monkeypatch, exchanges
) -> None:
    monkeypatch.setattr(settings, "llm_context_tokens", 100)

    messages = build_messages(make_character(), "晚安", [], conversation(exchanges), "zh")

    assert [m["role"] for m in messages] == ["system", "user"]
