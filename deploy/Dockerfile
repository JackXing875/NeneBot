# Build:  docker build -f deploy/Dockerfile -t nenebot .
# Run:    docker compose -f deploy/docker_compose.yml up --build

# ---- Web UI ----
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Python dependencies ----
FROM python:3.12-slim AS python-deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---- Runtime ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"
RUN useradd --create-home appuser
WORKDIR /app

COPY --from=python-deps /opt/venv /opt/venv
COPY src/ ./src/
COPY data/ ./data/
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Named volumes mount here. The directories must exist and belong to appuser,
# otherwise Docker creates them owned by root and the app cannot write to them.
RUN mkdir -p /app/vector_store /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /app/vector_store /home/appuser/.cache

USER appuser
EXPOSE 8000

# The first start downloads the embedding model and builds the vector index.
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
