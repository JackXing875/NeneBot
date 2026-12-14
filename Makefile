# Developer shortcuts. Run `make help` to list them.
PYTHON ?= python3
COMPOSE = docker compose -f deploy/docker_compose.yml
CODE = src tests scripts

.PHONY: help install dev serve index test lint format docker-up docker-down

help:
	@echo "install      Install Python (dev) and frontend dependencies"
	@echo "dev          Run the API and the Vite dev server"
	@echo "serve        Run the API only (serves frontend/dist if built)"
	@echo "index        Rebuild the vector index from DATA_PATH"
	@echo "test         Run the test suite"
	@echo "lint         Ruff lint + format check, mypy"
	@echo "format       Apply Ruff fixes and formatting"
	@echo "docker-up    Build and start the app and Redis with Docker Compose"
	@echo "docker-down  Stop the Docker Compose stack"

install:
	$(PYTHON) -m pip install -r requirements-dev.txt
	cd frontend && npm ci

dev:
	$(PYTHON) -m src.cli dev

serve:
	$(PYTHON) -m src.cli serve

index:
	$(PYTHON) -m src.cli build-index

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check $(CODE)
	$(PYTHON) -m ruff format --check $(CODE)
	$(PYTHON) -m mypy src

format:
	$(PYTHON) -m ruff check --fix $(CODE)
	$(PYTHON) -m ruff format $(CODE)

docker-up:
	$(COMPOSE) up --build -d

docker-down:
	$(COMPOSE) down
