"""FastAPI app: chat API, health check, Telegram webhook and the bundled web UI."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.adapters.telegram import (
    TelegramBotAPI,
    TelegramBotRunner,
    configure_telegram_delivery,
    validate_telegram_webhook_secret,
)
from src.api.routers import chat_router
from src.core.config import settings
from src.core.http import install_http_layer
from src.core.logger import setup_logging
from src.runtime import RuntimeServices, build_runtime_services
from src.services.session_store import SessionStore

logger = logging.getLogger(__name__)


def _ping(store: SessionStore) -> bool:
    try:
        return bool(store.ping())
    except Exception:
        return False


def create_app(services: RuntimeServices | None = None) -> FastAPI:
    """Build the app. Pass `services` to skip loading models (used by tests)."""
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.services = services or build_runtime_services()
        app.state.telegram_runner = None
        if settings.telegram_bot_token:
            api = TelegramBotAPI(settings.telegram_bot_token)
            app.state.telegram_runner = TelegramBotRunner(api=api, services=app.state.services)
            if settings.telegram_mode.lower() == "webhook":
                await configure_telegram_delivery(api)
        yield

    app = FastAPI(
        title=settings.api_title,
        version=settings.api_version,
        description="Retrieval-augmented character chat API.",
        lifespan=lifespan,
    )
    install_http_layer(app)
    # Added last so it wraps everything, including 429 and 500 responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(chat_router)

    @app.get("/health", tags=["Ops"])
    async def health(request: Request) -> JSONResponse:
        current: RuntimeServices = request.app.state.services
        session_ok = await asyncio.to_thread(_ping, current.session_store)
        payload: dict[str, Any] = {
            "status": "ok" if session_ok else "degraded",
            "version": settings.api_version,
            "llm_provider": current.llm_client.provider_name,
            "llm_model": current.llm_client.model_name,
            "index_vectors": current.vector_store.size,
            "session_backend": current.session_store.backend_name,
        }
        return JSONResponse(payload, status_code=200 if session_ok else 503)

    @app.post(settings.telegram_webhook_path, include_in_schema=False)
    async def telegram_webhook(
        request: Request,
        update: dict[str, Any],
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
    ) -> dict[str, bool]:
        validate_telegram_webhook_secret(x_telegram_bot_api_secret_token)
        runner: TelegramBotRunner | None = request.app.state.telegram_runner
        if runner is None:
            raise HTTPException(status_code=503, detail="Telegram adapter is not configured.")
        await runner.handle_update(update)
        return {"ok": True}

    # The built web UI (frontend/dist) is served from the same origin when present.
    frontend_dist = Path(settings.frontend_dist_dir)
    if frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

    return app


app = create_app()
