"""The provider clients against a local HTTP server that answers like the real APIs."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from nenebot.core.config import settings
from nenebot.core.exceptions import LLMProviderUnavailableError
from nenebot.infrastructure.llm_base import BaseLLMClient, ChatMessages, estimate_tokens
from nenebot.runtime import create_llm_client

MESSAGES = [
    {"role": "system", "content": "You are Momo."},
    {"role": "user", "content": "Hi"},
    {"role": "assistant", "content": "Oh, you came!"},
    {"role": "user", "content": "How are you?"},
]


class FakeAPI(ThreadingHTTPServer):
    """Answers every POST with `status` and `body`, and keeps the requests."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), FakeAPIHandler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.status = 200
        self.body = ""
        self.requests: list[dict[str, Any]] = []
        self.authorization: str | None = None  # of the last request


class FakeAPIHandler(BaseHTTPRequestHandler):
    server: FakeAPI

    def do_POST(self) -> None:  # noqa: N802 (http.server naming)
        length = int(self.headers["Content-Length"])
        self.server.requests.append(json.loads(self.rfile.read(length)))
        self.server.authorization = self.headers["Authorization"]
        self.send_response(self.server.status)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(self.server.body.encode())

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


@pytest.fixture
def api(monkeypatch) -> Iterator[FakeAPI]:
    server = FakeAPI()
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setenv("no_proxy", "*")  # wins over NO_PROXY
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    monkeypatch.setattr(settings, "ollama_base_url", server.url)
    monkeypatch.setattr(settings, "openai_compat_base_url", server.url)
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    monkeypatch.setattr(settings, "openai_compat_api_key", "test")
    monkeypatch.setattr(settings, "llm_max_retries", 0)
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def make_llm(monkeypatch) -> Callable[..., BaseLLMClient]:
    def factory(provider: str, **changes: Any) -> BaseLLMClient:
        for name, value in {"llm_provider": provider, **changes}.items():
            monkeypatch.setattr(settings, name, value)
        return create_llm_client()

    return factory


def ask(llm: BaseLLMClient, messages: ChatMessages = MESSAGES) -> str:
    return asyncio.run(llm.chat(messages))


def ollama(*texts: str, stop_reason: str = "stop") -> str:
    lines = [{"message": {"role": "assistant", "content": text}} for text in texts]
    return "\n".join(
        json.dumps(line) for line in [*lines, {"done": True, "done_reason": stop_reason}]
    )


def openai(*texts: str, stop_reason: str = "stop") -> str:
    base = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m"}
    choices = [{"index": 0, "delta": {"content": t}, "finish_reason": None} for t in texts]
    choices.append({"index": 0, "delta": {}, "finish_reason": stop_reason})
    chunks = [*({**base, "choices": [choice]} for choice in choices), base]
    return "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"


def claude(*texts: str, stop_reason: str = "end_turn") -> str:
    message = {
        "id": "1",
        "type": "message",
        "role": "assistant",
        "content": [],
        "model": "m",
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }
    text_block = {"index": 0, "content_block": {"type": "text", "text": ""}}
    events: list[dict[str, Any]] = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", **text_block},
        *(
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": t}}
            for t in texts
        ),
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 1},
        },
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


def test_ollama(api, make_llm) -> None:
    api.body = ollama("你", "好")

    assert ask(make_llm("ollama", llm_context_tokens=16384, llm_max_tokens=100)) == "你好"

    request = api.requests[0]
    assert request["messages"] == MESSAGES
    assert request["options"]["num_ctx"] == 16384
    assert request["options"]["num_predict"] == 100
    assert request["options"]["num_keep"] == estimate_tokens(MESSAGES[:1])
    assert request["think"] is False


def test_ollama_errors_say_what_is_wrong(api, make_llm) -> None:
    api.status, api.body = 404, '{"error":"model \'qwen2.5\' not found"}'

    with pytest.raises(LLMProviderUnavailableError) as excinfo:
        ask(make_llm("ollama"))

    assert "model 'qwen2.5' not found" in str(excinfo.value.__cause__)


def test_openai_compatible_servers_get_standard_parameters_only(api, make_llm) -> None:
    api.body = openai("你", "好")

    assert ask(make_llm("openai", openai_compat_model="qwen3", llm_max_tokens=100)) == "你好"
    ask(make_llm("openai", llm_temperature_openai=0.5))

    request = {"model": "qwen3", "messages": MESSAGES, "stream": True, "max_tokens": 100}
    assert api.requests == [request, {**request, "temperature": 0.5}]


def test_prompt_and_reply_fit_into_the_context_of_the_server(api, make_llm) -> None:
    api.body = openai("ok")
    llm = make_llm("openai", llm_context_tokens=4096, llm_max_tokens=2048)

    for length in (100, 3000, 5000):
        ask(llm, [{"role": "user", "content": "字" * length}])

    assert [request["max_tokens"] for request in api.requests] == [2048, 1090, 1024]


@pytest.mark.parametrize(
    ("host", "parameters"),
    [
        ("api.deepseek.com", {"max_tokens": 100, "thinking": {"type": "disabled"}}),
        ("api.openai.com", {"max_completion_tokens": 100}),
    ],
)
def test_apis_that_differ_from_the_standard(api, make_llm, host, parameters) -> None:
    api.body = openai("ok")

    # The path stands in for the host name of the real API.
    ask(make_llm("openai", openai_compat_base_url=f"{api.url}/{host}", llm_max_tokens=100))

    [request] = api.requests
    assert {k: v for k, v in request.items() if k not in ("model", "messages", "stream")} == (
        parameters
    )


def test_openai_api_key_is_not_sent_to_other_servers(api, make_llm, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    api.body = openai("ok")

    ask(make_llm("openai", openai_compat_api_key=None))

    assert api.authorization == "Bearer none"


@pytest.mark.parametrize(
    ("url", "warned"),
    [
        ("https://api.deepseek.com", True),
        ("https://api.openai.com/v1", True),
        ("http://127.0.0.1:1234/v1", False),
    ],
)
def test_a_missing_key_is_reported_at_startup(make_llm, caplog, url, warned) -> None:
    make_llm("openai", openai_compat_base_url=url, openai_compat_api_key=None)

    assert ("OPENAI_COMPAT_API_KEY" in caplog.text) is warned


def test_claude_caches_everything_before_the_new_message(api, make_llm) -> None:
    api.body = claude("你", "好")

    assert ask(make_llm("claude", llm_max_tokens=100)) == "你好"

    def cached(text: str) -> list[dict[str, Any]]:
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    request = api.requests[0]
    assert request["max_tokens"] == 100
    assert request["system"] == cached("You are Momo.")
    assert request["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": cached("Oh, you came!")},
        {"role": "user", "content": "How are you?"},
    ]


def test_claude_answers_a_first_message_without_a_greeting(api, make_llm) -> None:
    api.body = claude("Hi")

    assert ask(make_llm("claude"), [MESSAGES[0], MESSAGES[-1]]) == "Hi"
    assert api.requests[0]["messages"] == [MESSAGES[-1]]


def test_claude_effort_is_sent_to_models_that_know_it(api, make_llm) -> None:
    api.body = claude("ok")

    ask(make_llm("claude", claude_model_name="claude-haiku-5-5"))
    ask(make_llm("claude", claude_model_name="claude-haiku-4-5-20251001"))

    assert [request.get("output_config") for request in api.requests] == [{"effort": "low"}, None]


@pytest.mark.parametrize(
    ("provider", "body"),
    [
        ("openai", openai("Well, ", stop_reason="content_filter")),
        ("claude", claude("Well, ", stop_reason="refusal")),
    ],
)
def test_a_reply_that_the_provider_breaks_off_is_an_error(api, make_llm, provider, body) -> None:
    api.body = body

    with pytest.raises(LLMProviderUnavailableError):
        ask(make_llm(provider))


@pytest.mark.parametrize(
    ("provider", "body"),
    [
        ("ollama", ollama("Well, ", stop_reason="length")),
        ("openai", openai("Well, ", stop_reason="length")),
        ("claude", claude("Well, ", stop_reason="max_tokens")),
    ],
)
def test_a_reply_that_gets_too_long_is_reported(api, make_llm, caplog, provider, body) -> None:
    api.body = body

    assert ask(make_llm(provider)) == "Well, "
    assert "cut off" in caplog.text


@pytest.mark.parametrize(
    ("provider", "body"),
    [
        ("ollama", ollama()),
        ("openai", openai("", " ")),
        ("claude", claude(stop_reason="max_tokens")),
    ],
)
def test_an_empty_reply_is_an_error(api, make_llm, provider, body) -> None:
    api.body = body

    with pytest.raises(LLMProviderUnavailableError, match="empty reply"):
        ask(make_llm(provider))
