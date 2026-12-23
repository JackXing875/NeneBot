"""HTTP behaviour through the real app stack (middleware, auth, error handlers)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from nenebot import __version__
from nenebot.core.config import settings
from nenebot.services.session_store import InMemorySessionStore
from tests.fakes import FakeLLMClient


def sse_events(body: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


def test_chat_works_with_default_settings(make_client) -> None:
    response = make_client().post("/v1/chat", json={"query": "你好", "top_k": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "stub-reply"
    assert body["session_id"]
    assert body["references"][0]["historical_query"] == "你喜欢吃什么？"
    assert response.headers["X-Request-ID"]


def test_chat_continues_a_session(make_client, fake_session_store) -> None:
    client = make_client()
    first = client.post("/v1/chat", json={"query": "你好"}).json()
    client.post("/v1/chat", json={"query": "晚安", "session_id": first["session_id"]})

    history = fake_session_store.get_history(first["session_id"])
    assert [m["content"] for m in history[2:]] == ["你好", "stub-reply", "晚安", "stub-reply"]


def test_a_requested_language_is_kept_for_the_session(make_client) -> None:
    llm = FakeLLMClient()
    client = make_client(llm=llm)
    session_id = client.post("/v1/chat", json={"query": "please use English"}).json()["session_id"]
    for _ in range(2):
        client.post("/v1/chat", json={"query": "谢谢", "session_id": session_id})

    assert all(messages[-1]["content"].endswith("Reply in English.") for messages in llm.calls)


def test_replies_default_to_the_characters_language(make_client, make_character) -> None:
    llm = FakeLLMClient()
    client = make_client(llm=llm, character=make_character(language="en"))

    client.post("/v1/chat", json={"query": "hello"})
    client.post("/v1/chat", json={"query": "今天有点累"})

    prompts = [messages[-1]["content"] for messages in llm.calls]
    assert [prompt.endswith("请用中文回复。") for prompt in prompts] == [False, True]


def test_character_is_public_and_has_what_a_client_shows(
    make_client, make_character, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "secret-token")
    character = make_character(
        short_name="小桃",
        messages={"error": "诶……", "rate_limited": "慢一点啦", "offline": "断线了"},
        assets=("sprite.png",),
    )
    client = make_client(character=character)

    body = client.get("/v1/character").json()

    assert body == {
        "id": "momo",
        "name": "桃桃",
        "short_name": "小桃",
        "language": "zh",
        "greeting": "你来啦？",
        "messages": {"error": "诶……", "rate_limited": "慢一点啦", "offline": "断线了"},
        "sprite_url": "/v1/character/assets/sprite.png",
        "background_url": None,
    }
    image = client.get(body["sprite_url"])
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.text == "contents of sprite.png"


def test_only_the_assets_of_a_pack_can_be_downloaded(make_client) -> None:
    client = make_client()

    for path in ("../character.yaml", "..%2Fcharacter.yaml", "missing.png"):
        assert client.get(f"/v1/character/assets/{path}").status_code == 404


def test_health_is_public_and_describes_the_runtime(make_client, monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "secret-token")

    response = make_client().get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": __version__,
        "character": "momo",
        "llm_provider": "fake",
        "llm_model": "fake-model",
        "index_vectors": 0,
        "session_backend": "memory",
    }


def test_health_returns_503_when_session_backend_is_down(make_client) -> None:
    class DownStore(InMemorySessionStore):
        def ping(self) -> bool:
            raise ConnectionError("redis is down")

    response = make_client(session_store=DownStore()).get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"


@pytest.mark.parametrize(
    "headers",
    [{"Authorization": "Bearer secret-token"}, {"X-API-Key": "secret-token"}],
)
def test_configured_tokens_are_accepted(make_client, monkeypatch, headers) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "other-token, secret-token")

    response = make_client().post("/v1/chat", json={"query": "你好"}, headers=headers)

    assert response.status_code == 200


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_missing_or_wrong_token_is_rejected(make_client, monkeypatch, headers) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "secret-token")

    response = make_client().post("/v1/chat/stream", json={"query": "你好"}, headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "auth_required"


def test_rate_limit_returns_429_with_retry_after(make_client, monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_rate_limit_count", 2)
    client = make_client()

    statuses = [client.post("/v1/chat", json={"query": "你好"}).status_code for _ in range(2)]
    limited = client.post(
        "/v1/chat", json={"query": "你好"}, headers={"Origin": "http://example.com"}
    )

    assert statuses == [200, 200]
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.headers["access-control-allow-origin"] == "*"
    # Only chat is limited.
    assert client.get("/health").status_code == 200
    assert client.get("/v1/character").status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "x" * 4001},
        {"query": "你好", "top_k": 0},
        {"query": "你好", "session_id": "telegram:123456"},
        {"query": "你好", "session_id": "short"},
    ],
)
def test_invalid_requests_return_422(make_client, payload) -> None:
    response = make_client().post("/v1/chat", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["details"]


def test_stream_sends_meta_chunks_and_done(make_client, fake_session_store, monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_context_tokens", 100)  # too few to keep the greeting
    response = make_client().post("/v1/chat/stream", json={"query": "你好", "top_k": 1})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = sse_events(response.text)
    assert [event["type"] for event in events] == ["meta", "chunk", "chunk", "done"]
    assert events[0]["references"][0]["similarity_score"] == 0.92
    assert "".join(e["content"] for e in events if e["type"] == "chunk") == "stub-reply"
    history = fake_session_store.get_history(events[0]["session_id"])
    assert [m["content"] for m in history] == ["你好", "stub-reply"]


def test_stream_reports_llm_failure_then_finishes(make_client, fake_session_store) -> None:
    llm = FakeLLMClient(["一半"], fail_with=ConnectionError("provider went away"))

    response = make_client(llm=llm).post("/v1/chat/stream", json={"query": "你好"})

    events = sse_events(response.text)
    assert [event["type"] for event in events] == ["meta", "chunk", "error", "done"]
    assert events[2]["message"] == "（桃桃的思绪突然断开了……）"
    assert "你好" not in str(fake_session_store.get_history(events[0]["session_id"]))


def test_chat_maps_provider_failure_to_503(make_client) -> None:
    llm = FakeLLMClient([], fail_with=ConnectionError("provider went away"))

    response = make_client(llm=llm).post("/v1/chat", json={"query": "你好"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_unavailable"


def test_unexpected_errors_return_500_envelope(make_client) -> None:
    class BrokenStore(InMemorySessionStore):
        def get_history(self, session_id: str) -> list[dict[str, str]]:
            raise RuntimeError("boom")

    response = make_client(session_store=BrokenStore()).post(
        "/v1/chat", json={"query": "你好"}, headers={"X-Request-ID": "trace-123"}
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error.",
            "status_code": 500,
        },
        "request_id": "trace-123",
    }
    assert response.headers["X-Request-ID"] == "trace-123"


def test_unknown_routes_use_the_error_envelope(make_client) -> None:
    response = make_client().get("/v1/missing")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"


def test_unusable_request_ids_are_replaced(make_client) -> None:
    response = make_client().get("/health", headers={"X-Request-ID": "x" * 200})

    assert len(response.headers["X-Request-ID"]) == 32
