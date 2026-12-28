"""LLM client interface shared by all providers."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing

from nenebot.core.config import settings
from nenebot.core.exceptions import LLMProviderUnavailableError, LLMTimeoutError

logger = logging.getLogger(__name__)

ChatMessages = list[dict[str, str]]


def estimate_tokens(messages: ChatMessages) -> int:
    """Estimate how many tokens the messages have, on the high side for most models.

    In Chinese, Japanese and English, most of their tokens have at least three bytes. Phi-4 and
    Mistral 7B need up to a quarter more. Each message adds a few tokens that mark its role.
    """
    return sum(len(message["content"].encode()) // 3 + 6 for message in messages)


def check_stop_reason(reason: str | None) -> None:
    """Report a reply that is not complete, given the provider's reason for ending it."""
    if reason in ("length", "max_tokens", "model_context_window_exceeded"):
        logger.warning(
            "The reply was cut off (%s): LLM_MAX_TOKENS or LLM_CONTEXT_TOKENS may be too low.",
            reason,
        )
    # Claude refuses with the first, the others do with the second. The last two are DeepSeek's.
    elif reason in ("refusal", "content_filter", "insufficient_system_resource", "aborted"):
        raise RuntimeError(f"The LLM broke off its reply: {reason}")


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
        provider failure, an empty reply included. Transient errors are retried
        inside the provider SDKs.
        """
        replied = False
        async with aclosing(self._stream(messages)) as stream:
            while True:
                try:
                    # Same-task timeout: the provider stream never hops between tasks.
                    async with asyncio.timeout(settings.llm_timeout_seconds):
                        chunk = await anext(stream)
                except StopAsyncIteration:
                    break
                except TimeoutError as exc:
                    raise LLMTimeoutError() from exc
                except Exception as exc:
                    raise LLMProviderUnavailableError() from exc
                replied = replied or bool(chunk.strip())
                yield chunk
        # An empty message in the history would make some providers reject the rest of the
        # conversation.
        if not replied:
            raise LLMProviderUnavailableError(
                "The LLM returned an empty reply. If the model thinks before it answers, turn "
                "that off or raise LLM_MAX_TOKENS and LLM_CONTEXT_TOKENS. If only long "
                "conversations fail, the server allows less than LLM_CONTEXT_TOKENS."
            )

    async def chat(self, messages: ChatMessages) -> str:
        """Return the complete reply."""
        return "".join([chunk async for chunk in self.chat_stream(messages)])
