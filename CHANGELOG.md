# Changelog

## v0.9.0

Characters are swappable. Everything that makes a character lives in one directory, `characters/<id>/`, and `CHARACTER=<id>` selects it. `docs/tutorial.md` shows how to make one, and `docs/characters.md` describes the format.

### Added

- Character packs: card, rules, greeting, messages, topics and sample filters in `character.yaml`, plus optional background notes, dialogue samples, art and test messages. Mistakes in these files are reported with the field or line to fix.
- Characters can speak Chinese, English or Japanese. The language applies to the engine's part of the prompt, the web UI, the Telegram commands and the built-in intents, and it is the default reply language.
- `GET /v1/character`: name, greeting, art and messages of the character. The web UI takes them from there and waits for the server if it is still starting.
- `nenebot characters` lists the characters and checks their files. `nenebot evaluate` tests a character with its own messages against its samples and, with `--live`, against the LLM.
- `nenebot extract-samples` turns transcripts (`Name: what they say`) and translated KiriKiri scripts into samples for any character.
- `nenebot dev` and `nenebot serve --reload` also restart when a character changes.
- The embedding model follows the character's language: `BAAI/bge-small-zh-v1.5` for Chinese, as before, and `paraphrase-multilingual-MiniLM-L12-v2` for English and Japanese. `EMBEDDING_MODEL_NAME` overrides it.
- `/health` reports the character.
- Guyu (谷雨), an original example character in Chinese with samples, art and test messages: `CHARACTER=guyu`. `docs/tutorial.md` builds her from scratch.

### Fixed

- The model did not know the character's greeting, so a reply to it ("same here") made no sense to it.
- A reply language the user asked for was forgotten after the next message.
- Nene's sample filter missed some explicit lines. They are now left out of the index, along with replies that are only sounds or punctuation.
- In the web UI, scrolled messages were hidden behind the name tag, and on phones the send button stuck out of the chat panel.
- `nenebot dev` with a `PORT` other than 8000 started a web UI that could not reach the API.

### Changed

- The vector index is rebuilt by itself when the samples or the embedding model changed, so `nenebot build-index` is optional. Every character has its own index in `vector_store/<id>/`.
- Conversations in Redis are kept separately for each character.
- The rate limit counts chat requests only.
- Telegram's `/start` shows the character's greeting.
- The GIF of Nene is back at the top of the READMEs.

### Removed (breaking)

- The settings `DATA_PATH`, `VECTOR_INDEX_PATH`, `KNOWLEDGE_META_PATH` and `VECTOR_DIM`. `CHARACTER`, `CHARACTERS_DIR` and `VECTOR_STORE_DIR` take their place.
- `scripts/evaluate_nene_quality.py` and `nenebot.evaluation.*`, replaced by `nenebot evaluate`.
- `extract_nene_ks.py`, `build_nene_corpus.py` and `promote_dataset.py` in `scripts/`, replaced by `nenebot extract-samples`. It adds to the character's samples directly and never changes existing ones. Lines of some minor characters are no longer mistaken for Nene's.
- `data/README.md`; its contents moved to `docs/characters.md`.

### Upgrading from v0.8

After updating, install the dependencies again (`uv sync`, or `pip install -r requirements.txt -e .`). If you use `nenebot serve`, also rebuild the web UI (`cd frontend && npm ci && npm run build`).

Then move your own samples and art to Nene's directory:

```bash
mkdir -p characters/nene/assets
mv data/raw/train.jsonl characters/nene/samples.jsonl
mv frontend/public/nene_sprite.png characters/nene/assets/sprite.png
mv frontend/public/bg_room.png characters/nene/assets/background.png
```

If you changed `_CHARACTER_CARD` or `data/persona/nene.md`, move your changes to `character.yaml` and `persona.md` in `characters/nene/`. If you set `EMBEDDING_MODEL_NAME` in `.env`, remove it to get the right model for each character's language. The files directly in `vector_store/` are no longer used and can be deleted. Conversations stored in Redis start over.

## v0.8.0

A smaller core: the operations layer from the 0.6/0.7 previews is removed, bugs that broke the default setup are fixed, the repository no longer ships content from the game, and the code is an installable `nenebot` package with locked dependencies. NeneBot is now positioned as a lightweight character chat engine with Ayachi Nene as its reference character (see `docs/ROADMAP.md`).

### Fixed

- With default settings (no tokens), `/v1/chat` and `/v1/chat/stream` returned 403, so the web UI could not chat; `/health` returned 403 as well, failing the Railway health check.
- Streaming was buffered: the whole reply arrived at once at the end. Chunks are now forwarded as they arrive, and `LLM_TIMEOUT_SECONDS` limits the wait for the next chunk rather than the whole reply.
- `LLM_PROVIDER=claude` failed on every request (`temperature` was passed to `messages.stream`). Sampling parameters are no longer sent to Claude.
- Rate-limited requests returned 500 instead of 429. They now return 429 with `Retry-After`, and error responses carry CORS headers.
- `frontend/package.json` and its lockfile were never committed (a `*.json` ignore rule), so a fresh clone could not build the web UI.
- `pip install -r requirements.txt` pulled CUDA PyTorch (several GB); it now installs the CPU build.
- Docker: the index was rebuilt on every start, volume mount points were owned by root, and Redis was published on the host's port 6379.
- Files named `*:Zone.Identifier` broke checkouts on Windows.
- JSON logs dropped `extra` fields, and an import-time `logging.basicConfig` kept the JSON formatter from being installed.
- Telegram polling stopped at the first network error; it now retries.
- Clients could pass any `session_id`, including Telegram ones (`telegram:<chat_id>`). Session ids are now validated and queries are limited to 4,000 characters.
- Two rules of the character card were joined on one line.

### Removed (breaking)

- Content from *Sanoba Witch*: the game scripts (`data/raw/jp_routes/`), translations, extracted dialogue (`data/raw/train.jsonl`), sprite, background and the README GIF. Out of the box the bot replies from the character card alone; `data/README.md` explains how to add samples and art you have the right to use. These paths are now ignored by git. **Updating an older clone deletes these files from it**, because git no longer tracks them: copy them elsewhere first, then put them back.
- Admin console (`/admin`, `/admin/api/*`), including online dataset import and index rebuild. Use `nenebot build-index` or `scripts/promote_dataset.py`.
- `/metrics`, `/health/live`, `/health/ready`, OpenTelemetry tracing and audit logging. `/health` stays, is public, and returns 503 when the session backend is down.
- Named, scoped API identities and the token registry file. `API_AUTH_ENABLED`, `API_AUTH_REGISTRY_PATH` and the `name|scope:token` syntax are gone: `API_AUTH_TOKENS` is a plain comma-separated list, and setting it turns authentication on.
- Settings `LLM_TEMPERATURE_CLAUDE`, `MAX_KNOWLEDGE_IMPORT_BYTES`, `TRACING_*` and `METRICS_ENABLED`. Unknown keys in `.env` are now ignored instead of stopping startup.
- `scripts/launch.py`, `scripts/init_vector_db.py`, `scripts/preprocess.py`, `scripts/build_docker.sh`, `scripts/run_linter.sh`, `RELEASE_CHECKLIST.md`.
- Unused dependencies: aiofiles, python-dotenv, tqdm, opentelemetry-api, opentelemetry-sdk.
- The `src` package is now `nenebot`: imports, `uvicorn src.main:app` and `python -m src.cli` change to `nenebot.*`, `uvicorn nenebot.main:app` and `nenebot` (or `python -m nenebot`).
- `requirements-dev.txt` and the `API_VERSION` setting. Dev tools are the `dev` dependency group in `pyproject.toml`, and the version comes from `nenebot.__version__`.

### Changed

- One entry point: `nenebot serve | dev | telegram | build-index` (also `python -m nenebot`).
- Dependencies are declared in `pyproject.toml` and pinned in `uv.lock`. `uv sync` installs them; `requirements.txt` is generated from the lock for pip (`pip install -r requirements.txt -e .`), and `make lock` refreshes both. The Docker image installs from the lock with uv.
- Python 3.11 or newer is required (3.10 is end of life).
- The vector index is built on first start when missing or incompatible, and written atomically.
- Retries are left to the provider SDKs (`LLM_MAX_RETRIES`).
- Embedding and session I/O run in worker threads instead of blocking the event loop.
- In-memory sessions are capped; the least recently used are evicted first.
- The Makefile is a developer task runner (through `uv run`). CI also checks formatting and types, builds the frontend, runs an end-to-end smoke test (`scripts/smoke_test.py`, a fake LLM, no API key) on a fresh pip install, and builds and tests the Docker image.
- Contributor docs: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, issue and pull request templates, and Dependabot for Python, npm, GitHub Actions and Docker.
- Without dialogue samples the embedding model, and PyTorch with it, is not loaded, so the server starts in well under a second.
- `build-index` points to `data/README.md` when `DATA_PATH` is missing; `scripts/build_nene_corpus.py` no longer requires an existing `train.jsonl`.
- The web UI shows a gradient and hides the sprite when the character art is missing.

## v0.6.0b1

Preview release focused on production groundwork and admin operations.

### Added

- Redis-backed session persistence with memory fallback.
- Structured logging, request IDs, health endpoints, metrics, and optional tracing.
- API token auth with named identities and scope separation for `chat` and `ops`.
- Telegram adapter with polling and webhook support.
- Read-only admin console at `/admin`.
- Knowledge base admin workflow:
  - dataset overview
  - JSONL dry-run validation
  - dataset import
  - vector index rebuild
- Release checklist for preview validation.

### Improved

- LLM timeout / retry / failure handling and metrics.
- Environment layering via `APP_ENV`.
- Test coverage for auth, admin, metrics, tracing, Telegram, and resilience flows.

### Notes

- This is a preview/beta-style release, not a final stable release.
- Recommended validation path:
  - run `ruff`
  - run `pytest`
  - build frontend
  - verify `/admin` and knowledge workflows
