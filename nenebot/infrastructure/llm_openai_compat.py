"""OpenAI-compatible provider (DeepSeek, OpenAI, Qwen API, vLLM, ...)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages


class OpenAICompatClient(BaseLLMClient):
    """Point OPENAI_COMPAT_BASE_URL / OPENAI_COMPAT_API_KEY at any compatible API."""

    provider_name = "openai_compat"

    def __init__(self) -> None:
        self._client = AsyncOpenAI(
            api_key=settings.openai_compat_api_key,
            base_url=settings.openai_compat_base_url,
            max_retries=settings.llm_max_retries,
        )
        self.model_name = settings.openai_compat_model

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        stream = await self._client.chat.completions.create(
            model=self.model_name,
            messages=cast(list[ChatCompletionMessageParam], messages),
            stream=True,
            temperature=settings.llm_temperature_openai,
            max_tokens=settings.llm_max_tokens_openai,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
