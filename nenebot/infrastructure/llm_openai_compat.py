"""OpenAI-compatible provider (DeepSeek, OpenAI, Qwen API, vLLM, ...)."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from typing import Any, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import (
    BaseLLMClient,
    ChatMessages,
    check_stop_reason,
)

logger = logging.getLogger(__name__)


class OpenAICompatClient(BaseLLMClient):
    """Point OPENAI_COMPAT_BASE_URL / OPENAI_COMPAT_API_KEY at any compatible API."""

    provider_name = "openai_compat"

    def __init__(self) -> None:
        self._client = AsyncOpenAI(
            # Without a key, the SDK would send OPENAI_API_KEY to whatever server this is.
            api_key=settings.openai_compat_api_key or "none",
            base_url=settings.openai_compat_base_url,
            max_retries=settings.llm_max_retries,
        )
        self.model_name = settings.openai_compat_model
        # OpenAI itself renamed this parameter; other servers may only know the old name.
        is_openai = "api.openai.com" in settings.openai_compat_base_url
        limit = "max_completion_tokens" if is_openai else "max_tokens"
        self._options: dict[str, Any] = {limit: settings.llm_max_tokens}
        if settings.llm_temperature_openai is not None:
            self._options["temperature"] = settings.llm_temperature_openai
        is_deepseek = "api.deepseek.com" in settings.openai_compat_base_url
        if (is_deepseek or is_openai) and not settings.openai_compat_api_key:
            logger.warning("OPENAI_COMPAT_API_KEY is not set: the API will refuse every message.")
        if is_deepseek:
            # DeepSeek's models think by default, which only delays a chat reply.
            self._options["extra_body"] = {"thinking": {"type": "disabled"}}

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        stream = await self._client.chat.completions.create(
            model=self.model_name,
            messages=cast(list[ChatCompletionMessageParam], messages),
            stream=True,
            **self._options,
        )
        async for chunk in stream:
            for choice in chunk.choices or []:  # none in a chunk that only reports the usage
                if choice.delta.content:
                    yield choice.delta.content
                check_stop_reason(choice.finish_reason)
