"""Command-line entry point: `nenebot {serve,dev,telegram,build-index}` (or `python -m nenebot`)."""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from nenebot.core.config import PROJECT_ROOT, settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nenebot", description="Run NeneBot.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser(
        "serve", aliases=["local", "web"], help="Run the API server (serves frontend/dist too)."
    )
    serve.add_argument("--host", default=settings.host)
    serve.add_argument("--port", type=int, default=settings.port)
    serve.add_argument("--reload", action="store_true", help="Restart on code changes.")
    serve.set_defaults(handler=run_serve)

    dev = subparsers.add_parser("dev", help="Run the API server and the Vite dev server.")
    dev.add_argument("--host", default=settings.host)
    dev.add_argument("--port", type=int, default=settings.port)
    dev.add_argument("--frontend-port", type=int, default=5173)
    dev.add_argument("--skip-ollama-check", action="store_true")
    dev.add_argument(
        "--boot-timeout",
        type=int,
        default=180,
        help="Seconds to wait for the API (the first run downloads a model and builds the index).",
    )
    dev.set_defaults(handler=run_dev)

    telegram = subparsers.add_parser("telegram", help="Run the Telegram bot (long polling).")
    telegram.set_defaults(handler=run_telegram)

    build_index = subparsers.add_parser(
        "build-index", help="Rebuild the vector index from DATA_PATH."
    )
    build_index.set_defaults(handler=run_build_index)

    return parser


def build_backend_command(*, host: str, port: int, reload: bool) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "nenebot.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    if reload:
        command.append("--reload")
    return command


def build_frontend_command(*, port: int) -> list[str]:
    # Resolve the full path so Windows can start npm.cmd without a shell.
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("`npm` was not found. Install Node.js 20.19+ to run the web UI.")
    return [npm, "run", "dev", "--", "--host", "0.0.0.0", "--port", str(port)]


def url_responds(url: str, timeout: float = 2) -> bool:
    """Return whether an HTTP server answers at `url` (any status code)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True  # it answered, e.g. 503 while a dependency is down
    except (urllib.error.URLError, OSError, ValueError):
        return False


def ensure_ollama_running(children: list[subprocess.Popen[bytes]]) -> None:
    """Start `ollama serve` if the Ollama provider is selected and not reachable."""
    if settings.llm_provider != "ollama":
        return
    tags_url = settings.ollama_base_url.rstrip("/") + "/api/tags"
    if url_responds(tags_url):
        return
    if shutil.which("ollama") is None:
        raise RuntimeError(
            "LLM_PROVIDER=ollama but the `ollama` command was not found. "
            "Install Ollama or choose another provider in .env."
        )
    children.append(
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    )
    for _ in range(10):
        if url_responds(tags_url):
            return
        time.sleep(1)
    raise RuntimeError("Started `ollama serve`, but the Ollama API is still unreachable.")


def terminate_processes(children: Sequence[subprocess.Popen[bytes]]) -> None:
    for process in reversed(children):
        if process.poll() is None:
            process.terminate()
    deadline = time.monotonic() + 5
    for process in reversed(children):
        if process.poll() is None:
            try:
                process.wait(timeout=max(deadline - time.monotonic(), 0.1))
            except subprocess.TimeoutExpired:
                process.kill()


def run_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("nenebot.main:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def run_telegram(_: argparse.Namespace) -> int:
    from nenebot.adapters.telegram import main as telegram_main

    asyncio.run(telegram_main())
    return 0


def run_build_index(_: argparse.Namespace) -> int:
    from nenebot.core.logger import setup_logging
    from nenebot.services.knowledge import build_index

    if not Path(settings.data_path).is_file():
        print(f"No dataset at {settings.data_path}; see data/README.md.", file=sys.stderr)
        return 1
    setup_logging(settings.log_level)
    build_index()
    return 0


def run_dev(args: argparse.Namespace) -> int:
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    if not (frontend_dir / "node_modules").is_dir():
        raise RuntimeError("Frontend dependencies are missing. Run `npm ci` in frontend/ first.")

    probe_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    health_url = f"http://{probe_host}:{args.port}/health"
    children: list[subprocess.Popen[bytes]] = []
    try:
        if not args.skip_ollama_check:
            ensure_ollama_running(children)

        backend = subprocess.Popen(
            build_backend_command(host=args.host, port=args.port, reload=True), cwd=PROJECT_ROOT
        )
        children.append(backend)
        frontend = subprocess.Popen(
            build_frontend_command(port=args.frontend_port), cwd=frontend_dir
        )
        children.append(frontend)

        deadline = time.monotonic() + args.boot_timeout
        while not url_responds(health_url, timeout=1):
            if backend.poll() is not None:
                return backend.returncode or 1
            if time.monotonic() > deadline:
                print(f"The API did not start within {args.boot_timeout} seconds.")
                return 1
            time.sleep(0.5)

        print("NeneBot dev mode is running.")
        print(f"  Web UI: http://localhost:{args.frontend_port}")
        print(f"  API   : http://localhost:{args.port}/docs")
        print("Press Ctrl+C to stop.")
        while True:
            for process in (backend, frontend):
                if process.poll() is not None:
                    return process.returncode or 0
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    finally:
        terminate_processes(children)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
