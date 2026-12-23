"""Builds the messages sent to the LLM from a character pack."""

from __future__ import annotations

from typing import Any

from nenebot.character import Character
from nenebot.locales import LOCALES, Language
from nenebot.services.language_mode import possible_languages


def build_messages(
    character: Character,
    query: str,
    samples: list[dict[str, Any]],
    history: list[dict[str, str]],
    response_language: Language,
) -> list[dict[str, str]]:
    """Return the system prompt, the greeting, the session's history and the user's message.

    Everything that changes from turn to turn is in the last message. LLMs process a
    beginning they have seen before much faster, and providers charge less for it.
    """
    messages = [{"role": "system", "content": build_system_prompt(character)}]
    # The user has read the greeting and may be answering it. Many models want the
    # first message to be the user's, so a neutral one goes before it. Small models
    # tend to stay in the greeting's language, so other languages go without.
    if response_language == character.language:
        messages += [
            {"role": "user", "content": character.locale.conversation_start},
            {"role": "assistant", "content": character.greeting},
        ]
    content = _build_user_message(character, query, samples, response_language)
    return [*messages, *history, {"role": "user", "content": content}]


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
