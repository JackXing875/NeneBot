# Build:  docker build -f deploy/Dockerfile -t nenebot .
# Run:    docker compose -f deploy/docker_compose.yml up --build

# ---- Web UI ----
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Python dependencies, pinned by uv.lock ----
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM python:3.12-slim AS python-deps
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# The app runs from /app (see CMD), so only the dependencies go into the venv.
RUN uv sync --locked --no-dev --no-install-project

# ---- Runtime ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"
RUN useradd --create-home appuser
WORKDIR /app

COPY --from=python-deps /opt/venv /opt/venv
COPY nenebot/ ./nenebot/
COPY characters/ ./characters/
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Named volumes mount here. The directories must exist and belong to appuser,
# otherwise Docker creates them owned by root and the app cannot write to them.
RUN mkdir -p /app/vector_store /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /app/vector_store /home/appuser/.cache

USER appuser
EXPOSE 8000

# With dialogue samples, the first start downloads the embedding model and
# builds the vector index; without them the server is ready in seconds.
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# Inside the container, `python -m nenebot build-index` rebuilds the index.
CMD ["uvicorn", "nenebot.main:app", "--host", "0.0.0.0", "--port", "8000"]
