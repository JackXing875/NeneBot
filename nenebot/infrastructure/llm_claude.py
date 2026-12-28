"""Anthropic Claude provider."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

import anthropic
from anthropic import Omit, omit
from anthropic.types import OutputConfigParam, TextBlockParam

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages, check_stop_reason


def _cached(text: str) -> list[TextBlockParam]:
    """Have Claude cache the prompt up to the end of this text."""
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


class ClaudeClient(BaseLLMClient):
    """Claude takes the system prompt as a separate field, not as a message.

    Sampling parameters (temperature/top_p) are not sent: current Claude
    models and API versions reject them.
    """

    provider_name = "claude"

    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            max_retries=settings.llm_max_retries,
        )
        self.model_name = settings.claude_model_name
        # Current models think before they reply; for chat a little is enough.
        # Haiku 4.5 and Sonnet 4.5 reject the setting (and do not think unless asked to).
        self._effort: OutputConfigParam | Omit = (
            omit if "-4-5" in self.model_name else {"effort": "low"}
        )

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        # The last message is new; the next request repeats everything before it.
        system, *earlier, last = messages
        turns: list[Any] = [*earlier, last]
        if earlier:
            turns[-2] = {**earlier[-1], "content": _cached(earlier[-1]["content"])}
        async with self._client.messages.stream(
            model=self.model_name,
            max_tokens=settings.llm_max_tokens,
            output_config=self._effort,
            system=_cached(system["content"]),
            messages=turns,
        ) as stream:
            async for text in stream.text_stream:
                yield text
            check_stop_reason((await stream.get_final_message()).stop_reason)
