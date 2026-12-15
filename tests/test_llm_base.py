"""Streaming guard shared by all LLM providers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from contextlib import aclosing

import pytest

from nenebot.core.config import settings
from nenebot.core.exceptions import LLMProviderUnavailableError, LLMTimeoutError
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages
from tests.fakes import FakeLLMClient


def arrival_times(llm: BaseLLMClient) -> list[tuple[str, float]]:
    async def run() -> list[tuple[str, float]]:
        started = time.perf_counter()
        return [(chunk, time.perf_counter() - started) async for chunk in llm.chat_stream([])]

    return asyncio.run(run())


def test_chunks_are_relayed_as_soon_as_they_arrive() -> None:
    arrivals = arrival_times(FakeLLMClient(["a", "b", "c"], delay=0.15))

    assert [chunk for chunk, _ in arrivals] == ["a", "b", "c"]
    first, last = arrivals[0][1], arrivals[-1][1]
    assert first < 0.3
    assert last - first >= 0.25


def test_silence_longer_than_the_timeout_raises(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)

    with pytest.raises(LLMTimeoutError):
        arrival_times(FakeLLMClient(["late"], delay=0.5))


def test_long_replies_are_fine_while_chunks_keep_coming(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.2)

    arrivals = arrival_times(FakeLLMClient(["a"] * 5, delay=0.08))

    assert len(arrivals) == 5
    assert arrivals[-1][1] > 0.2


def test_provider_errors_become_unavailable_errors() -> None:
    with pytest.raises(LLMProviderUnavailableError) as excinfo:
        arrival_times(FakeLLMClient(["a"], fail_with=ConnectionError("down")))

    assert isinstance(excinfo.value.__cause__, ConnectionError)


def test_chat_returns_the_joined_reply() -> None:
    assert asyncio.run(FakeLLMClient(["你", "好"]).chat([])) == "你好"


def test_provider_stream_is_closed_when_the_consumer_stops_early() -> None:
    closed: list[bool] = []

    class TrackingLLM(FakeLLMClient):
        async def _stream(self, messages: ChatMessages) -> AsyncGenerator[str, None]:
            try:
                yield "a"
                yield "b"
            finally:
                closed.append(True)

    async def read_one() -> None:
        async with aclosing(TrackingLLM().chat_stream([])) as stream:
            async for _ in stream:
                break

    asyncio.run(read_one())

    assert closed == [True]
