"""Ollama provider: local models through the /api/chat streaming endpoint."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator

import httpx

from nenebot.core.config import settings
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages


class OllamaClient(BaseLLMClient):
    provider_name = "ollama"

    def __init__(self) -> None:
        self.model_name = settings.llm_model_name
        self._url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
        self._options = {
            "temperature": settings.llm_temperature_ollama,
            "top_p": settings.llm_top_p_ollama,
        }

    async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,
            "options": self._options,
        }
        # trust_env=False keeps http(s)_proxy variables from routing local
        # Ollama traffic through a proxy (a common cause of 502 errors).
        timeout = settings.llm_timeout_seconds
        async with httpx.AsyncClient(trust_env=False, timeout=timeout) as client:
            async with client.stream("POST", self._url, json=payload) as response:
                response.raise_for_status()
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
