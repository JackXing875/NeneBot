"""LLM client interface shared by all providers."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing

from nenebot.core.config import settings
from nenebot.core.exceptions import LLMProviderUnavailableError, LLMTimeoutError

ChatMessages = list[dict[str, str]]


class BaseLLMClient(ABC):
    """Providers implement `_stream`; callers use `chat_stream` or `chat`."""

    provider_name: str = "unknown"
    model_name: str = "unknown"

    @abstractmethod
    def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        """Yield text chunks straight from the provider."""

    async def chat_stream(self, messages: ChatMessages) -> AsyncIterator[str]:
        """Relay chunks as soon as the provider produces them.

        Raises `LLMTimeoutError` when the provider sends nothing for
        `LLM_TIMEOUT_SECONDS`, and `LLMProviderUnavailableError` for any other
        provider failure. Transient errors are retried inside the provider SDKs.
        """
        async with aclosing(self._stream(messages)) as stream:
            while True:
                try:
                    # Same-task timeout: the provider stream never hops between tasks.
                    async with asyncio.timeout(settings.llm_timeout_seconds):
                        chunk = await anext(stream)
                except StopAsyncIteration:
                    return
                except TimeoutError as exc:
                    raise LLMTimeoutError() from exc
                except Exception as exc:
                    raise LLMProviderUnavailableError() from exc
                yield chunk

    async def chat(self, messages: ChatMessages) -> str:
        """Return the complete reply."""
        return "".join([chunk async for chunk in self.chat_stream(messages)])
