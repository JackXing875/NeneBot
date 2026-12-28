from __future__ import annotations

import fakeredis
import pytest

from nenebot.core.config import settings
from nenebot.runtime import build_runtime_services, create_session_store


@pytest.mark.parametrize(("card", "warned"), [("你是桃桃。", False), ("她" * 3000, True)])
def test_a_card_that_leaves_little_memory_is_reported(
    make_character, monkeypatch, caplog, card, warned
) -> None:
    monkeypatch.setattr(settings, "llm_context_tokens", 4096)

    build_runtime_services(make_character(card=card))

    assert ("remember little" in caplog.text) is warned


def test_sessions_are_stored_in_redis_if_configured(make_character, monkeypatch) -> None:
    monkeypatch.setattr(settings, "session_backend", "redis")
    monkeypatch.setattr("redis.Redis.from_url", fakeredis.FakeRedis.from_url)

    assert create_session_store(make_character()).backend_name == "redis"
