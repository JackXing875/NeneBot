"""Intents: moods and topics found by keywords, used to pick fitting samples.

The built-in ones (intents.yaml) cover what comes up in any chat. A character pack
adds its own topics in character.yaml, or replaces a built-in by reusing its name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path

import yaml

from nenebot.character import Character, Intent
from nenebot.locales import Language


@cache
def _builtin_intents() -> dict[Language, dict[str, Intent]]:
    text = Path(__file__).with_name("intents.yaml").read_text(encoding="utf-8")
    return {
        language: {name: Intent.model_validate(intent) for name, intent in intents.items()}
        for language, intents in yaml.safe_load(text).items()
    }


def _any_of(words: Iterable[str]) -> re.Pattern[str]:
    """Match any of the words. Latin words match whole words only, in any case."""
    parts = [
        rf"(?<![a-z]){re.escape(word)}(?![a-z])" if word.isascii() else re.escape(word)
        for word in words
    ]
    return re.compile("|".join(parts) or r"(?!)", re.IGNORECASE)  # (?!) never matches


class IntentMatcher:
    """Finds a character's intents in messages and samples."""

    def __init__(self, character: Character) -> None:
        intents = {**_builtin_intents()[character.language], **character.intents}
        self._keywords = {name: _any_of(intent.keywords) for name, intent in intents.items()}
        self._reply_keywords = {
            name: _any_of(intent.reply_keywords) for name, intent in intents.items()
        }
        self.on_topic_only = {name for name, intent in intents.items() if intent.on_topic_only}

    def find(self, text: str) -> set[str]:
        """Return the intents whose keywords appear in the text."""
        return {name for name, pattern in self._keywords.items() if pattern.search(text)}

    def is_fitting_reply(self, intent: str, reply: str) -> bool:
        """Return whether the reply has one of the intent's reply keywords."""
        return bool(self._reply_keywords[intent].search(reply))
