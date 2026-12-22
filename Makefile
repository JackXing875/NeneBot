# Developer shortcuts. Run `make help` to list them.
# Commands run through uv (https://docs.astral.sh/uv/). Without uv, activate a
# virtualenv that has NeneBot installed and pass RUN= (for example `make test RUN=`).
RUN ?= uv run
COMPOSE = docker compose -f deploy/docker_compose.yml
CODE = nenebot tests scripts

.PHONY: help install dev serve index test lint format smoke lock requirements docker-up docker-down

help:
	@echo "install       Install Python (dev) and frontend dependencies with uv and npm"
	@echo "dev           Run the API and the Vite dev server"
	@echo "serve         Run the API only (serves frontend/dist if built)"
	@echo "index         Rebuild the vector index of the current character"
	@echo "test          Run the test suite"
	@echo "lint          Ruff lint + format check, mypy"
	@echo "format        Apply Ruff fixes and formatting"
	@echo "smoke         Start the app against a fake LLM and check the main endpoints"
	@echo "lock          Update uv.lock after changing dependencies, then requirements.txt"
	@echo "requirements  Regenerate requirements.txt (pinned, for pip) from uv.lock"
	@echo "docker-up     Build and start the app and Redis with Docker Compose"
	@echo "docker-down   Stop the Docker Compose stack"

install:
	uv sync
	cd frontend && npm ci

dev:
	$(RUN) nenebot dev

serve:
	$(RUN) nenebot serve

index:
	$(RUN) nenebot build-index

test:
	$(RUN) pytest

lint:
	$(RUN) ruff check $(CODE)
	$(RUN) ruff format --check $(CODE)
	$(RUN) mypy nenebot

format:
	$(RUN) ruff check --fix $(CODE)
	$(RUN) ruff format $(CODE)

smoke:
	$(RUN) python scripts/smoke_test.py

lock:
	uv lock
	$(MAKE) requirements

requirements:
	@{ \
	  echo '# Pinned runtime dependencies for pip, generated from uv.lock by `make lock`.'; \
	  echo '# Do not edit by hand: change pyproject.toml, then run `make lock`.'; \
	  echo '#'; \
	  echo '# CPU-only PyTorch: the small embedding model does not need a GPU, and the'; \
	  echo '# default Linux wheels pull several GB of CUDA libraries.'; \
	  echo '--extra-index-url https://download.pytorch.org/whl/cpu'; \
	  echo; \
	  uv export --frozen --no-dev --no-hashes --no-emit-project --no-header; \
	} > requirements.txt

docker-up:
	$(COMPOSE) up --build -d

docker-down:
	$(COMPOSE) down
