"""Builds the messages sent to the LLM from a character pack."""

from __future__ import annotations

from typing import Any

from nenebot.character import Character
from nenebot.locales import Language


def build_messages(
    character: Character,
    query: str,
    samples: list[dict[str, Any]],
    history: list[dict[str, str]],
    response_language: Language,
) -> list[dict[str, str]]:
    """Return the system prompt, the greeting, the session's history and the user's message."""
    messages = [
        {"role": "system", "content": build_system_prompt(character, samples, response_language)}
    ]
    # The user has read the greeting and may be answering it. Many models want the
    # first message to be the user's, so a neutral one goes before it. Small models
    # tend to stay in the greeting's language, so other languages go without.
    if response_language == character.language:
        messages += [
            {"role": "user", "content": character.locale.conversation_start},
            {"role": "assistant", "content": character.greeting},
        ]
    return [*messages, *history, {"role": "user", "content": query}]


def build_system_prompt(
    character: Character, samples: list[dict[str, Any]], response_language: Language
) -> str:
    """Join the card, the rules, the persona notes, the reply language and the samples."""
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

    language = locale.language_names[response_language]
    sections.append(f"{locale.language_title}\n{locale.language_note.format(language=language)}")

    lines = [
        locale.sample.format(
            n=i,
            score=sample["similarity_score"],
            user=character.user_name,
            query=sample["query_text"],
            name=name,
            reply=sample["bot_response"],
        )
        for i, sample in enumerate(samples, 1)
    ]
    sections.append("\n".join([locale.samples_title, *(lines or [locale.no_samples])]))
    return "\n\n".join(sections)
