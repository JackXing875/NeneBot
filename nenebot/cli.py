"""Command-line entry point: `nenebot <command>` (or `python -m nenebot <command>`)."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from nenebot.character import CharacterError, character_ids, load_character
from nenebot.core.config import PROJECT_ROOT, settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nenebot", description="Run NeneBot.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser(
        "serve", aliases=["local", "web"], help="Run the API server (serves frontend/dist too)."
    )
    serve.add_argument("--host", default=settings.host)
    serve.add_argument("--port", type=int, default=settings.port)
    serve.add_argument(
        "--reload", action="store_true", help="Restart when the code or a character changes."
    )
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

    characters = subparsers.add_parser(
        "characters", help="List the character packs and check them for mistakes."
    )
    characters.set_defaults(handler=run_characters)

    build_index = subparsers.add_parser(
        "build-index", help="Rebuild the vector index of the current character."
    )
    build_index.set_defaults(handler=run_build_index)

    extract = subparsers.add_parser(
        "extract-samples", help="Add samples for the current character from scripts or transcripts."
    )
    extract.add_argument(
        "paths", nargs="+", type=existing_path, metavar="PATH", help="A file, or a folder of *.txt."
    )
    extract.add_argument(
        "--speaker",
        action="append",
        metavar="NAME",
        help="The character's name in the files, if it is not the one in the pack. Repeatable.",
    )
    extract.add_argument("--dry-run", action="store_true", help="Show the result, write nothing.")
    extract.set_defaults(handler=run_extract_samples)

    evaluate = subparsers.add_parser(
        "evaluate", help="Check the current character against its evals.yaml."
    )
    evaluate.add_argument("--live", action="store_true", help="Also check replies from the LLM.")
    evaluate.set_defaults(handler=run_evaluate)

    return parser


def existing_path(value: str) -> Path:
    path = Path(value)
    if not path.exists():
        raise argparse.ArgumentTypeError(f"{value} does not exist")
    return path


def build_backend_command(*, host: str, port: int) -> list[str]:
    address = ["--host", host, "--port", str(port)]
    return [sys.executable, "-m", "nenebot", "serve", *address, "--reload"]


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

    load_character()  # a broken pack should fail here, with a readable message
    if args.reload:
        uvicorn.run(
            "nenebot.main:app",
            host=args.host,
            port=args.port,
            reload=True,
            reload_dirs=[str(PROJECT_ROOT / "nenebot"), settings.characters_dir],
            reload_includes=["*.yaml", "*.md", "*.jsonl", "sprite.*", "background.*"],
        )
    else:
        uvicorn.run("nenebot.main:app", host=args.host, port=args.port)
    return 0


def run_telegram(_: argparse.Namespace) -> int:
    from nenebot.adapters.telegram import main as telegram_main

    asyncio.run(telegram_main())
    return 0


def run_characters(_: argparse.Namespace) -> int:
    from nenebot.services.sample_index import load_samples

    broken = 0
    for character_id in character_ids():
        marker = "*" if character_id == settings.character else " "
        try:
            character = load_character(character_id)
            samples = len(load_samples(character))
        except CharacterError as exc:
            broken += 1
            print(f"{marker} {character_id}: {exc}")
            continue
        images = [name for name in ("sprite", "background") if character.image(name)]
        details = [f"{samples} samples", *(images or ["no art"])]
        print(f"{marker} {character_id}: {character.name} ({', '.join(details)})")
    print("\n* in use. Set CHARACTER=<id> to switch; see docs/characters.md to add one.")
    return 1 if broken else 0


def run_build_index(_: argparse.Namespace) -> int:
    from nenebot.core.logger import setup_logging
    from nenebot.services.embedding_svc import EmbeddingService
    from nenebot.services.sample_index import build_index, embedding_model, load_samples

    setup_logging(settings.log_level)
    character = load_character()
    samples = load_samples(character)
    if not samples:
        raise CharacterError(f"No samples in {character.samples_path}; see docs/characters.md.")
    build_index(character, samples, EmbeddingService(embedding_model(character)))
    return 0


def run_extract_samples(args: argparse.Namespace) -> int:
    from nenebot.extraction import append_samples, extract_samples

    character = load_character()
    names = set(args.speaker or [character.name, character.short_name])
    files = [
        file
        for path in args.paths
        for file in (sorted(path.rglob("*.txt")) if path.is_dir() else [path])
    ]
    found = extract_samples(character, files, names)
    if not (found.samples or found.known or found.excluded):
        hint = "No dialogue was found; docs/characters.md describes the formats."
        if found.others:
            others = ", ".join(f"{name} ({n})" for name, n in found.others.most_common(10))
            hint = f"Choose the character with --speaker. Others found: {others}."
        raise CharacterError(f"No replies by {' or '.join(sorted(names))}. {hint}")
    print(
        f"{len(files)} files: {len(found.samples)} new samples for {character.name}, "
        f"{found.known} known or repeated, {found.excluded} left out by exclude_samples."
    )
    if args.dry_run:
        for user, reply in found.samples[:10]:
            print(f"  {user} -> {reply}")
        print("Nothing was written.")
    elif found.samples:
        append_samples(character, found.samples)
        print(f"Added to {character.samples_path}.")
    return 0


def run_evaluate(args: argparse.Namespace) -> int:
    from nenebot.evaluation import Check, check_replies, check_samples, load_cases
    from nenebot.runtime import create_llm_client, create_rag_pipeline

    def report(title: str, checks: list[Check]) -> bool:
        print(f"\n{title}")
        for check in checks:
            print(f"  {'--' if check.problems else 'ok'}  {check.message} -> {check.reply}")
            for problem in check.problems:
                print(f"      {problem}")
        passed = sum(not check.problems for check in checks)
        print(f"  {passed}/{len(checks)} passed")
        return passed == len(checks)

    character = load_character()
    cases = load_cases(character)
    rag = create_rag_pipeline(character)
    passed = True
    if rag.vector_store.size:
        passed = report("Best sample for each message", check_samples(rag, cases))
    if args.live:
        llm = create_llm_client()
        checks = asyncio.run(check_replies(rag, llm, cases))
        passed = report(f"Replies from {llm.model_name}", checks) and passed
    elif not rag.vector_store.size:
        print("This character has no samples to check. Use --live to check the LLM's replies.")
    return 0 if passed else 1


def run_dev(args: argparse.Namespace) -> int:
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    if not (frontend_dir / "node_modules").is_dir():
        raise RuntimeError("Frontend dependencies are missing. Run `npm ci` in frontend/ first.")

    probe_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    api_url = f"http://{probe_host}:{args.port}"
    children: list[subprocess.Popen[bytes]] = []
    try:
        if not args.skip_ollama_check:
            ensure_ollama_running(children)

        backend = subprocess.Popen(
            build_backend_command(host=args.host, port=args.port), cwd=PROJECT_ROOT
        )
        children.append(backend)
        frontend = subprocess.Popen(
            build_frontend_command(port=args.frontend_port),
            cwd=frontend_dir,
            env={**os.environ, "API_URL": api_url},
        )
        children.append(frontend)

        deadline = time.monotonic() + args.boot_timeout
        while not url_responds(f"{api_url}/health", timeout=1):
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
    try:
        return int(args.handler(args))
    except CharacterError as exc:
        print(f"nenebot: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
