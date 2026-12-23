# Contributing to NeneBot

Thanks for helping! Bug reports, fixes, documentation and features from the [roadmap](docs/ROADMAP.md) are all welcome. For anything larger than a small fix, please open an issue or a discussion first so we can agree on the approach.

欢迎用中文提交 issue、讨论和 PR 描述。

## Ground rules

- **No game content.** Do not add text, audio or art from *Sanoba Witch* or any other work you do not own, including in tests and screenshots. Keep your own dialogue samples and art local; the [character guide](docs/characters.md) explains where they go.
- **Characters** in this repository are examples, so there are only a few. To propose one, open an issue first; its text and art must be original work that you can license under the GPL.
- **No secrets.** Never commit `.env`, API keys or tokens. Tests must not call real LLM providers or need network access.
- Be kind and constructive: this project follows the [Code of Conduct](CODE_OF_CONDUCT.md).
- Report security problems privately, as described in [SECURITY.md](SECURITY.md), not in public issues.

## Development setup

You need Python 3.11+, Node.js 20.19+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/JackXing875/NeneBot.git
cd NeneBot
cp .env.example .env
make install    # uv sync (with the dev tools) + npm ci in frontend/
make dev        # API on :8000, web UI on http://localhost:5173
```

Without uv, create a virtualenv and run `pip install -r requirements.txt -e . --group dev` (pip 25.1 or newer), then call the make targets with `RUN=`, for example `make test RUN=`.

## Before you open a pull request

```bash
make format     # apply Ruff fixes and formatting
make lint       # ruff check, ruff format --check, mypy (strict)
make test       # pytest
make smoke      # start the app against a fake LLM and check the main endpoints
```

If you changed the web UI, also run `npm run build` in `frontend/`. CI runs all of this, plus the smoke test and `CHARACTER=guyu nenebot evaluate` on a fresh pip install, and a Docker build. Run the evaluation yourself if you changed Guyu's samples, the intents or the retrieval.

- **Tests** go through the real HTTP stack (`TestClient` with the real middleware and dependencies) and use fakes for the LLM and the embedding model.
- **Dependencies** are declared in `pyproject.toml`. After changing them, run `make lock` and commit `uv.lock` and `requirements.txt` together. Keep the core small: optional integrations should not add required dependencies.
- **Changelog:** add a line under "Unreleased" in [CHANGELOG.md](CHANGELOG.md) for anything users will notice.
- **Docs:** update both [README.md](README.md) and [README_ch.md](README_ch.md) when behavior or commands change. If you cannot write one of the languages, say so in the pull request and we will help.

## Commits and pull requests

- Keep each pull request focused on one change; split unrelated changes.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `fix: ...`, `feat(telegram): ...`, `docs: ...`, with `!` for breaking changes (`refactor!: ...`).
- Describe what changed and why, and how you tested it.

## License

By contributing, you agree that your contributions are licensed under the project's [GNU GPL v3.0](LICENSE).
