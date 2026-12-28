"""Ollama provider: local models through the /api/chat streaming endpoint."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator

import httpx

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import (
    BaseLLMClient,
    ChatMessages,
    check_stop_reason,
    estimate_tokens,
)


class OllamaClient(BaseLLMClient):
    provider_name = "ollama"

    def __init__(self) -> None:
        self.model_name = settings.llm_model_name
        self._url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
        self._options = {
            "temperature": settings.llm_temperature_ollama,
            "top_p": settings.llm_top_p_ollama,
            "num_ctx": settings.context_tokens,
            "num_predict": settings.llm_max_tokens,
        }

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,
            "think": False,  # the user would wait without seeing anything
            # When the context overflows, Ollama drops the oldest part of it. That must not
            # be the first message, which describes the character.
            "options": {**self._options, "num_keep": estimate_tokens(messages[:1])},
        }
        # trust_env=False keeps http(s)_proxy variables from routing local
        # Ollama traffic through a proxy (a common cause of 502 errors).
        # A model may need long to answer, but a host that is there connects at once.
        timeout = httpx.Timeout(settings.llm_timeout_seconds, connect=5.0)
        async with httpx.AsyncClient(trust_env=False, timeout=timeout) as client:
            async with client.stream("POST", self._url, json=payload) as response:
                if not response.is_success:  # such as "model 'qwen2.5' not found"
                    raise RuntimeError(f"Ollama: {response} {(await response.aread()).decode()}")
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "error" in data:
                        raise RuntimeError(f"Ollama error: {data['error']}")
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                    check_stop_reason(data.get("done_reason"))
