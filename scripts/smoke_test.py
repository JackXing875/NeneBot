#!/usr/bin/env python3
"""End-to-end smoke test: run NeneBot against a fake LLM and exercise the API.

    python scripts/smoke_test.py
        Starts `python -m nenebot serve` itself with a small test character. It has
        no dialogue samples, so no embedding model, API key or network access is
        needed, and the developer's .env is not read.

    python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --llm-port 11500
        Checks a server that is already running, such as the Docker image in
        CI. Start it with OLLAMA_BASE_URL=http://127.0.0.1:11500 so it reaches
        the fake LLM this script serves on that port.

Only the standard library is used, so the script runs with any Python 3.11+.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLY_CHUNKS = ["Hello", " from the", " smoke test."]
REPLY = "".join(REPLY_CHUNKS)
CHUNK_DELAY_SECONDS = 0.3

CHARACTER_FILES = {
    "character.yaml": """\
name: Smokey
language: en
greeting: Ready when you are.
card: You are Smokey, a character in an automated test.
""",
    "assets/sprite.svg": '<svg xmlns="http://www.w3.org/2000/svg"/>',
}

# Talk to the servers directly, even if the shell sets HTTP(S)_PROXY.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class SmokeTestError(Exception):
    """A check failed."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeTestError(message)


def passed(message: str) -> None:
    print(f"  ok  {message}", flush=True)


# --- Fake LLM ---------------------------------------------------------------


class FakeLLMServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int) -> None:
        super().__init__(("127.0.0.1", port), FakeOllamaHandler)
        self.requests: list[dict[str, Any]] = []


class FakeOllamaHandler(BaseHTTPRequestHandler):
    """Answers Ollama's streaming /api/chat with a fixed reply, a chunk at a time."""

    server: FakeLLMServer

    def do_POST(self) -> None:  # noqa: N802 (http.server naming)
        if self.path != "/api/chat":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        self.server.requests.append(json.loads(self.rfile.read(length)))
        # HTTP/1.0 without Content-Length: the body ends when the connection closes.
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for chunk in REPLY_CHUNKS:
            self._write_line({"message": {"role": "assistant", "content": chunk}, "done": False})
            time.sleep(CHUNK_DELAY_SECONDS)
        self._write_line({"message": {"role": "assistant", "content": ""}, "done": True})

    def _write_line(self, data: dict[str, Any]) -> None:
        self.wfile.write(json.dumps(data).encode() + b"\n")
        self.wfile.flush()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


@contextmanager
def fake_llm(port: int) -> Iterator[FakeLLMServer]:
    server = FakeLLMServer(port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


# --- NeneBot under test -----------------------------------------------------


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def nenebot_server(llm_port: int, workdir: Path) -> Iterator[tuple[str, subprocess.Popen[bytes]]]:
    for name, text in CHARACTER_FILES.items():
        path = workdir / "characters" / "smokey" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    port = free_port()
    no_proxy = ",".join(filter(None, ["127.0.0.1,localhost", os.environ.get("NO_PROXY")]))
    env = {
        **os.environ,
        # Import this checkout, from a working directory without a .env file.
        "PYTHONPATH": os.pathsep.join(filter(None, [str(PROJECT_ROOT), os.getenv("PYTHONPATH")])),
        "NO_PROXY": no_proxy,
        "no_proxy": no_proxy,
        "LLM_PROVIDER": "ollama",
        "OLLAMA_BASE_URL": f"http://127.0.0.1:{llm_port}",
        "LLM_MODEL_NAME": "smoke-test",
        "CHARACTER": "smokey",
        "CHARACTERS_DIR": str(workdir / "characters"),
        "VECTOR_STORE_DIR": str(workdir / "vector_store"),
        # Without samples the embedding model is never loaded: make a download fail.
        "HF_HUB_OFFLINE": "1",
        "SESSION_BACKEND": "memory",
        "API_AUTH_TOKENS": "",
        "TELEGRAM_BOT_TOKEN": "",
    }
    command = [sys.executable, "-m", "nenebot", "serve", "--host", "127.0.0.1", "--port", str(port)]
    with open(workdir / "server.log", "wb") as log:
        process = subprocess.Popen(command, cwd=workdir, env=env, stdout=log, stderr=log)
    try:
        yield f"http://127.0.0.1:{port}", process
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


# --- HTTP helpers -----------------------------------------------------------


def http(
    method: str, url: str, payload: dict[str, Any] | None = None, timeout: float = 30
) -> tuple[int, str, bytes]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read()


def stream_events(url: str, payload: dict[str, Any]) -> list[tuple[float, dict[str, Any]]]:
    """POST and collect server-sent events with their arrival times."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
    )
    events: list[tuple[float, dict[str, Any]]] = []
    with _OPENER.open(request, timeout=30) as response:
        expect(response.status == 200, f"POST /v1/chat/stream returned {response.status}")
        for raw_line in response:
            line = raw_line.decode("utf-8").rstrip("\r\n")
            if line.startswith("data: "):
                events.append((time.monotonic(), json.loads(line[len("data: ") :])))
    return events


def wait_until_healthy(
    base_url: str, timeout: float, process: subprocess.Popen[bytes] | None = None
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise SmokeTestError(f"the server exited with code {process.returncode}")
        try:
            status, _, _ = http("GET", f"{base_url}/health", timeout=2)
            if status == 200:
                return
        except OSError:
            pass
        time.sleep(0.25)
    raise SmokeTestError(f"no healthy response from {base_url}/health within {timeout:.0f}s")


# --- Checks -----------------------------------------------------------------


def run_checks(base_url: str, llm: FakeLLMServer, check_ui: bool) -> None:
    status, _, body = http("GET", f"{base_url}/health")
    expect(status == 200, f"GET /health returned {status}: {body[:300]!r}")
    health = json.loads(body)
    expect(health.get("status") == "ok", f"unexpected health payload: {health}")
    expect(health.get("llm_provider") == "ollama", f"server is not using Ollama: {health}")
    passed(
        f"GET /health: version {health.get('version')}, character {health.get('character')}, "
        f"{health.get('index_vectors')} vectors, {health.get('session_backend')} sessions"
    )

    status, _, body = http("GET", f"{base_url}/v1/character")
    expect(status == 200, f"GET /v1/character returned {status}: {body[:300]!r}")
    character = json.loads(body)
    expect(bool(character.get("name") and character.get("greeting")), f"incomplete: {character}")
    for key in ("sprite_url", "background_url"):
        if character.get(key):
            status, content_type, _ = http("GET", f"{base_url}{character[key]}")
            expect(status == 200, f"GET {character[key]} returned {status}")
            expect(content_type.startswith("image/"), f"{key} is {content_type}")
    passed(f"GET /v1/character describes {character['name']}")

    status, _, body = http("GET", f"{base_url}/openapi.json")
    expect(status == 200, f"GET /openapi.json returned {status}")
    paths = json.loads(body).get("paths", {})
    expect({"/v1/chat", "/v1/chat/stream"} <= set(paths), f"chat routes missing: {sorted(paths)}")
    passed("GET /openapi.json lists the chat routes")

    if check_ui:
        status, content_type, body = http("GET", f"{base_url}/")
        expect(status == 200, f"GET / returned {status}")
        expect("text/html" in content_type and b'id="app"' in body, "GET / is not the web UI")
        passed("GET / serves the web UI")
    else:
        print("  --  GET / skipped: frontend/dist is not built", flush=True)

    query = "Hi, who are you?"
    status, _, body = http("POST", f"{base_url}/v1/chat", {"query": query})
    expect(status == 200, f"POST /v1/chat returned {status}: {body[:300]!r}")
    chat = json.loads(body)
    expect(chat.get("reply") == REPLY, f"unexpected reply: {chat.get('reply')!r}")
    session_id = chat.get("session_id")
    expect(bool(session_id), "no session_id in the reply")
    expect(bool(llm.requests), "the fake LLM received no request")
    messages = llm.requests[-1].get("messages", [])
    expect(bool(messages) and messages[0].get("role") == "system", "no system prompt sent")
    expect(character["name"] in messages[0]["content"], "the system prompt lacks the character")
    expect(messages[-1] == {"role": "user", "content": query}, f"last message: {messages[-1:]}")
    passed("POST /v1/chat returns the model's reply")

    followup = "And what do you like?"
    events = stream_events(
        f"{base_url}/v1/chat/stream", {"query": followup, "session_id": session_id}
    )
    kinds = [event.get("type") for _, event in events]
    expect(kinds[:1] == ["meta"] and kinds[-1:] == ["done"], f"unexpected events: {kinds}")
    expect("error" not in kinds, "the stream reported an error")
    expect(events[0][1].get("session_id") == session_id, "the stream started a new session")
    chunks = [(at, event) for at, event in events if event.get("type") == "chunk"]
    expect("".join(event["content"] for _, event in chunks) == REPLY, "streamed reply differs")
    spread = chunks[-1][0] - chunks[0][0] if len(chunks) > 1 else 0.0
    expect(spread >= CHUNK_DELAY_SECONDS, f"chunks arrived together ({spread:.2f}s): buffered?")
    passed(f"POST /v1/chat/stream sends {len(chunks)} chunks as they are generated")

    history = llm.requests[-1].get("messages", [])
    expect({"role": "assistant", "content": REPLY} in history, "the first turn was not kept")
    passed("the session keeps the conversation history")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base-url", help="Check this running server instead of starting one.")
    parser.add_argument(
        "--llm-port", type=int, default=0, help="Port for the fake LLM (default: any free port)."
    )
    parser.add_argument(
        "--timeout", type=float, default=60, help="Seconds to wait for the server to be healthy."
    )
    args = parser.parse_args(argv)

    try:
        with fake_llm(args.llm_port) as llm:
            if args.base_url:
                base_url = args.base_url.rstrip("/")
                print(f"Checking {base_url}", flush=True)
                wait_until_healthy(base_url, args.timeout)
                run_checks(base_url, llm, check_ui=True)
            else:
                with tempfile.TemporaryDirectory(prefix="nenebot-smoke-") as tmp:
                    workdir = Path(tmp)
                    llm_port = int(llm.server_address[1])
                    with nenebot_server(llm_port, workdir) as (base_url, process):
                        print(f"Started `nenebot serve` at {base_url}", flush=True)
                        try:
                            wait_until_healthy(base_url, args.timeout, process)
                            check_ui = (PROJECT_ROOT / "frontend" / "dist").is_dir()
                            run_checks(base_url, llm, check_ui)
                        except SmokeTestError:
                            log = (workdir / "server.log").read_text(errors="replace")
                            print("--- server log (last 40 lines) ---", file=sys.stderr)
                            print("\n".join(log.splitlines()[-40:]), file=sys.stderr)
                            raise
    except SmokeTestError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
