"""Builds the messages sent to the LLM from a character pack."""

from __future__ import annotations

from typing import Any

from nenebot.character import Character
from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import ChatMessages, estimate_tokens
from nenebot.locales import LOCALES, Language
from nenebot.services.language_mode import possible_languages


def build_messages(
    character: Character,
    query: str,
    samples: list[dict[str, Any]],
    history: list[dict[str, str]],
    response_language: Language,
) -> list[dict[str, str]]:
    """Return the system prompt, the newest part of the history that fits, and the message.

    Everything that changes from turn to turn is in the last message. LLMs process a
    beginning they have seen before much faster, and providers charge less for it.
    """
    system = {"role": "system", "content": build_system_prompt(character)}
    content = _build_user_message(character, query, samples, response_language)
    message = {"role": "user", "content": content}
    room = settings.context_tokens - settings.reply_tokens - estimate_tokens([system, message])
    recent = keep_newest(history, room)
    return [system, *recent, message]


def keep_newest(history: ChatMessages, max_tokens: int) -> ChatMessages:
    """Return the history if it fits, and otherwise its newest part.

    That leaves a quarter of the room free. The conversation can grow for a while before it
    is cut again, which makes the LLM read all of it again.
    """
    excess = estimate_tokens(history) - max_tokens
    if excess <= 0:
        return history
    excess += max_tokens // 4
    oldest: ChatMessages = []
    while history and excess > 0:
        oldest, history = history[:2], history[2:]
        excess -= estimate_tokens(oldest)
    # Only a long text leaves another quarter free. "Go on" refers to its end, so that stays.
    if -excess > max(max_tokens // 4, 100):
        history = [*_shorten(oldest, -excess), *history]
    return history


def _shorten(exchange: ChatMessages, max_tokens: int) -> ChatMessages:
    """Return the end of its texts."""
    shorter = min(estimate_tokens([message]) for message in exchange)
    size = 3 * (max(max_tokens // 2, max_tokens - shorter) - 6)  # in bytes, see estimate_tokens
    return [
        {**message, "content": message["content"].rstrip().encode()[-size:].decode(errors="ignore")}
        for message in exchange
    ]


def build_system_prompt(character: Character) -> str:
    """Join the card, the rules and the persona notes."""
    locale = character.locale
    name = character.short_name

    rules = [rule.format(name=name) for rule in locale.rules] + character.rules
    sections = [
        character.card,
        "\n".join([locale.rules_title, *(f"{i}. {rule}" for i, rule in enumerate(rules, 1))]),
    ]
    if character.persona:
        note = locale.persona_note.format(name=name)
        sections.append(f"{locale.persona_title}\n{note}\n\n{character.persona}")
    return "\n\n".join(sections)


def _build_user_message(
    character: Character,
    query: str,
    samples: list[dict[str, Any]],
    response_language: Language,
) -> str:
    """Join the samples, the user's message and, if it is not obvious, the reply language."""
    locale = character.locale
    sections = []
    if samples:
        lines = [
            locale.sample.format(
                n=i,
                score=sample["similarity_score"],
                user=character.user_name,
                query=sample["query_text"],
                name=character.short_name,
                reply=sample["bot_response"],
            )
            for i, sample in enumerate(samples, 1)
        ]
        sections.append("\n".join([locale.samples_title, *lines]))
    sections.append(f"{locale.message_title}\n{query}")

    foreign = response_language != character.language
    if foreign or response_language not in possible_languages(query):
        note = LOCALES[response_language].reply_in_this_language
        if foreign:
            name = locale.language_names[response_language]
            note = locale.other_language.format(language=name) + note
        sections.append(f"{locale.language_title}\n{note}")
    return "\n\n".join(sections)
