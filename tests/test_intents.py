from __future__ import annotations

import pytest

from nenebot.locales import LOCALES
from nenebot.services.intents import IntentMatcher, _builtin_intents


@pytest.mark.parametrize(
    ("language", "message", "expected"),
    [
        ("zh", "今天好累啊，谢谢你陪我", {"comfort", "gratitude", "affection"}),
        ("zh", "晚饭吃什么", set()),
        ("en", "Hi! I'm so TIRED today", {"greeting", "comfort"}),
        ("en", "My retired uncle went hiking in Delhi", set()),  # "tired" and "hi" inside words
        ("ja", "今日は疲れました……ありがとう", {"comfort", "gratitude"}),
    ],
)
def test_builtin_intents(make_character, language, message, expected) -> None:
    matcher = IntentMatcher(make_character(language=language))

    assert matcher.find(message) == expected


def test_every_language_has_the_same_builtin_intents() -> None:
    intents = _builtin_intents()

    assert set(intents) == set(LOCALES)
    assert len({frozenset(by_name) for by_name in intents.values()}) == 1


def test_latin_keywords_match_next_to_chinese_text(make_character) -> None:
    matcher = IntentMatcher(make_character(intents={"games": {"keywords": ["Switch"]}}))

    assert matcher.find("我们玩switch吧") == {"games"}


def test_a_pack_adds_intents_and_replaces_builtin_ones(make_character) -> None:
    matcher = IntentMatcher(
        make_character(
            intents={
                "gratitude": {"keywords": ["多谢"], "reply_keywords": ["小意思"]},
                "past": {"keywords": ["转学前"], "on_topic_only": True},
            }
        )
    )

    assert matcher.find("谢谢") == set()
    assert matcher.find("多谢，晚安") == {"gratitude", "greeting"}
    assert matcher.is_fitting_reply("gratitude", "小意思！")
    assert not matcher.is_fitting_reply("past", "转学前……")  # it has no reply keywords
    assert "past" in matcher.on_topic_only
