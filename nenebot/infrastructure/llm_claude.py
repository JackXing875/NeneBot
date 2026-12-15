"""Anthropic Claude provider."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import cast

import anthropic
from anthropic.types import MessageParam

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages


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

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        async with self._client.messages.stream(
            model=self.model_name,
            max_tokens=settings.llm_max_tokens_claude,
            system=system,
            messages=cast(list[MessageParam], turns),
        ) as stream:
            async for text in stream.text_stream:
                yield text
