<div align="center">

# NeneBot

<img src="assets/nene.gif" width="300" alt="Ayachi Nene">

<p>
  <b>A lightweight, self-hosted character chat engine</b><br>
  Reference character: Ayachi Nene from <i>Sanoba Witch</i>
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Node.js-20.19%2B-339933.svg?style=flat-square&logo=node.js&logoColor=white" alt="Node.js">
  <img src="https://img.shields.io/badge/FastAPI-009688.svg?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Vue-3-4FC08D.svg?style=flat-square&logo=vuedotjs&logoColor=white" alt="Vue">
  <img src="https://img.shields.io/badge/FAISS-1877F2.svg?style=flat-square&logo=meta&logoColor=white" alt="FAISS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPLv3-green.svg?style=flat-square" alt="License"></a>
</p>

[**中文文档**](README_ch.md) · [Quick start](#quick-start) · [API](#http-api) · [Customizing](#customizing-the-character) · [Roadmap](docs/ROADMAP.md)

</div>

---

NeneBot gives a character a voice. You provide a character card and, optionally, **dialogue samples**. For each message, NeneBot embeds it (`BAAI/bge-small-zh-v1.5`), finds the closest sample lines with FAISS, reranks them by intent and passes them to the LLM as tone references. It runs on your own machine or server, with the LLM of your choice.

The reference character is Ayachi Nene from *Sanoba Witch*. Making characters swappable without code changes is the next milestone on the [roadmap](docs/ROADMAP.md).

> [!NOTE]
> This repository contains no scripts, dialogue, sprites or backgrounds from the game. Out of the box NeneBot replies from the character card alone. [data/README.md](data/README.md) explains how to add dialogue samples and art you have the right to use.

## Features

- **Pluggable LLMs**: local [Ollama](https://ollama.com), Claude, DeepSeek or any OpenAI-compatible API, selected with `LLM_PROVIDER`.
- **Retrieval for tone**: cosine search over your dialogue samples plus intent-aware reranking; the index is built automatically on first start. Without samples, the embedding model is not even loaded.
- **Streaming chat**: server-sent events, so replies appear as they are generated.
- **Multi-turn memory** per session, in memory or in Redis.
- **Reply language** follows the user (Chinese, English, Japanese) and can be switched on request.
- **Web UI** (Vue 3 + Vite + Tailwind) served by the same process in production.
- **Telegram bot** via long polling or webhook.
- **Small ops surface**: one `/health` endpoint, JSON logs with request ids, optional bearer tokens, per-IP rate limiting.

## Quick start

Requirements: **Python 3.11+**, **Node.js 20.19+** (for the web UI) and one LLM provider.

```bash
git clone https://github.com/JackXing875/NeneBot.git
cd NeneBot
cp .env.example .env    # then pick your LLM provider (see below)
```

Choose a provider in `.env`:

```env
# Local Ollama (default): install Ollama, then `ollama pull qwen2.5`
LLM_PROVIDER=ollama
LLM_MODEL_NAME=qwen2.5

# DeepSeek or another OpenAI-compatible API
# LLM_PROVIDER=deepseek
# OPENAI_COMPAT_API_KEY=sk-...

# Claude
# LLM_PROVIDER=claude
# ANTHROPIC_API_KEY=...
```

> Without dialogue samples the server starts in seconds and replies from the character card alone. Once `data/raw/train.jsonl` exists ([data/README.md](data/README.md)), the next start downloads the embedding model (about 100 MB) and builds the vector index in `vector_store/`. This takes a minute or two; later starts reuse the index.

### Linux / macOS

```bash
./scripts/setup.sh   # once: virtualenv, Python and frontend dependencies, Ollama model, index if you have samples
./scripts/run.sh     # API on :8000 + web UI on http://localhost:5173
```

Or step by step, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync                  # .venv with the versions pinned in uv.lock, CPU-only PyTorch
(cd frontend && npm ci)
uv run nenebot dev
```

or with pip:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -e .   # the same pinned versions, CPU-only PyTorch
(cd frontend && npm ci)
nenebot dev
```

### Windows

Install Python 3.11+ (tick **Add Python to PATH**), Node.js LTS and, if you use it, Ollama. Copy `.env.example` to `.env`, then double-click **`start_windows.bat`**.

### One port, production-like

```bash
(cd frontend && npm ci && npm run build)
nenebot serve           # http://localhost:8000 (UI), /docs (API)
```

### Docker Compose (app + Redis)

```bash
docker compose -f deploy/docker_compose.yml up --build    # http://localhost:8000
```

Sessions are stored in Redis; the index and the model cache live in named volumes. The image includes your local dialogue samples and character art, if you have any, so keep it private.

### Railway

Fork the repository, create a Railway service from it and set `LLM_PROVIDER` plus the matching API key. `railway.toml` builds the UI, starts the server and uses `/health` as the health check. Set `API_AUTH_TOKENS` before sharing the URL. A deployment from the public repository has no dialogue samples; see [data/README.md](data/README.md#deployments).

### Telegram

Create a bot with `@BotFather`, set `TELEGRAM_BOT_TOKEN` in `.env`, then:

```bash
nenebot telegram
```

Commands: `/start`, `/help`, `/reset` (forget this chat), `/model`. For webhook delivery set `TELEGRAM_MODE=webhook`, `TELEGRAM_PUBLIC_BASE_URL` and optionally `TELEGRAM_WEBHOOK_SECRET`, and run the API server; Telegram then posts to `/integrations/telegram/webhook`.

## Command line

```text
nenebot serve        API server (also serves frontend/dist if built); --reload for development
nenebot dev          API server + Vite dev server (starts Ollama if needed)
nenebot telegram     Telegram bot, long polling
nenebot build-index  Rebuild the vector index from DATA_PATH
```

Run them in the activated virtualenv, or prefix them with `uv run`. `python -m nenebot` works the same way.

## Configuration

All settings are environment variables (or `.env`); see [`.env.example`](.env.example) for the full list.

| Setting | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `ollama` | `ollama`, `claude`, `deepseek` or `openai` |
| `LLM_TIMEOUT_SECONDS` | `120` | Give up when the provider sends nothing for this long |
| `API_AUTH_TOKENS` | empty | Comma-separated bearer tokens; empty leaves `/v1` open |
| `API_RATE_LIMIT_COUNT` / `_WINDOW_SECONDS` | `20` / `60` | Requests per client IP on `/v1` (0 disables) |
| `MATCH_THRESHOLD` | `0.55` | Cosine similarity a sample needs to count as a close match |
| `DATA_PATH` | `data/raw/train.jsonl` | Dialogue samples to index; optional ([data/README.md](data/README.md)) |
| `SESSION_BACKEND` | `memory` | `memory` or `redis` (`REDIS_URL`) |
| `CORS_ALLOW_ORIGINS` | `*` | Allowed browser origins |

## HTTP API

Interactive docs: `http://localhost:8000/docs`.

| Endpoint | Description |
| --- | --- |
| `POST /v1/chat` | `{"query": "...", "session_id": "...", "top_k": 3}` → `{"reply", "session_id", "references"}` |
| `POST /v1/chat/stream` | Same request, answered as server-sent events (below) |
| `GET /health` | Status, model, index size and session backend; `503` if the session backend is unreachable |

Stream events, in order:

```text
data: {"type": "meta", "session_id": "...", "references": [...]}
data: {"type": "chunk", "content": "..."}          (repeated)
data: {"type": "error", "message": "..."}          (only if generation failed)
data: {"type": "done"}
```

Omit `session_id` to start a conversation and send back the one you receive to continue it. When `API_AUTH_TOKENS` is set, `/v1` requires `Authorization: Bearer <token>` or `X-API-Key: <token>` (the web UI asks for the token once and remembers it). Errors share one shape, and every response carries an `X-Request-ID` header that also appears in the logs:

```json
{"error": {"code": "rate_limited", "message": "Too many requests.", "status_code": 429}, "request_id": "..."}
```

## Customizing the character

| What | Where |
| --- | --- |
| Persona and rules | `_CHARACTER_CARD` in [`nenebot/services/rag_pipeline.py`](nenebot/services/rag_pipeline.py) |
| Extra persona notes | [`data/persona/nene.md`](data/persona/nene.md) |
| Dialogue samples | `data/raw/train.jsonl` (JSONL, not tracked by git), then `nenebot build-index` |
| Sprite and background | `frontend/public/nene_sprite.png` and `bg_room.png` (not tracked by git) |

[data/README.md](data/README.md) describes the sample format and the scripts in `scripts/` that build samples from your own copy of the game. Making characters swappable without code changes is the next step on the [roadmap](docs/ROADMAP.md).

## Project layout

```text
nenebot/
  main.py               FastAPI app: chat API, /health, Telegram webhook, web UI
  cli.py                serve | dev | telegram | build-index
  runtime.py            builds the shared services
  api/                  routes and request/response models
  core/                 settings, logging, errors, auth, HTTP middleware
  infrastructure/       FAISS store; Ollama, Claude and OpenAI-compatible clients
  services/             RAG pipeline, chat turn, sessions, reply language, index builder
  adapters/telegram.py  Telegram bot
  evaluation/           offline quality checks for the Nene dataset
frontend/               Vue 3 web UI
data/                   persona notes; your dialogue samples go in data/raw/
deploy/                 Dockerfile and Docker Compose
scripts/                setup/run helpers and dataset tools
tests/
```

## Development

```bash
make install   # uv sync (with the dev tools) + npm ci
make lint      # ruff check, ruff format --check, mypy
make test      # pytest
make smoke     # start the app against a fake LLM and check the main endpoints
```

CI runs the checks on Python 3.11 and 3.12, builds the frontend, runs the smoke test on a fresh checkout installed with pip, and builds and tests the Docker image. Dependencies live in `pyproject.toml`; after changing them, run `make lock` to update `uv.lock` and the pinned `requirements.txt`. See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request and [CHANGELOG.md](CHANGELOG.md) for changes between versions.

## FAQ

<details>
<summary><b>The chat says "（宁宁的思绪突然断开了……）"</b></summary>

The LLM call failed. Check `http://localhost:8000/health` and the server log (search for the request id). With Ollama, make sure `ollama serve` is running and the model is pulled (`ollama run qwen2.5`); on Linux/WSL, an `http_proxy` variable can intercept local traffic. With a cloud API, check the key and that `LLM_PROVIDER` matches it.
</details>

<details>
<summary><b>Can I open <code>frontend/index.html</code> directly?</b></summary>

No. The page needs the API. Use `nenebot dev` (UI on port 5173) or build the UI and run `nenebot serve` (port 8000).
</details>

<details>
<summary><b>Where are Nene's lines and sprite?</b></summary>

They belong to Yuzusoft and are not distributed with this repository. Without them NeneBot replies from the character card alone and the web UI shows a plain background. See [data/README.md](data/README.md) to add samples and art you have the right to use.
</details>

<details>
<summary><b>Does it need a GPU?</b></summary>

No. The embedding model is small and runs on CPU, and both `uv sync` and `requirements.txt` install CPU-only PyTorch on Linux and Windows. The LLM runs wherever your provider runs.
</details>

## License

Code: [GNU GPL v3.0](LICENSE).

This is a non-commercial fan project for learning and research. *Sanoba Witch* (サノバウィッチ / 魔女的夜宴) and its characters, artwork and script are the property of Yuzusoft. This repository contains none of the game's script, dialogue, sprites or backgrounds; material you add yourself is not covered by the code license.
