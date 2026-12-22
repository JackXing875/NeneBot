"""HTTP plumbing: error envelope, exception handlers, request middleware, rate limit."""

from __future__ import annotations

import logging
import math
import re
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable, Mapping

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from nenebot.core.config import settings
from nenebot.core.exceptions import NeneBotError
from nenebot.core.logger import request_id_var

logger = logging.getLogger(__name__)

_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")


def error_response(
    code: str,
    message: str,
    status_code: int,
    *,
    headers: Mapping[str, str] | None = None,
    **extra: object,
) -> JSONResponse:
    """Build the standard error body: `{"error": {...}, "request_id": ...}`."""
    content = {
        "error": {"code": code, "message": message, "status_code": status_code},
        "request_id": request_id_var.get(),
        **extra,
    }
    return JSONResponse(status_code=status_code, content=content, headers=headers)


class RateLimiter:
    """Sliding-window request counter per client, kept in process memory."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)

    def retry_after(self, key: str) -> float | None:
        """Record a request; return seconds to wait if over the limit, else None."""
        if self.limit <= 0:
            return None
        now = time.monotonic()
        if len(self._hits) > 10_000:  # forget idle clients so memory stays bounded
            self._hits = defaultdict(
                deque, {k: v for k, v in self._hits.items() if v and now - v[-1] < self.window}
            )
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window - (now - hits[0])
        hits.append(now)
        return None


def install_http_layer(app: FastAPI) -> None:
    """Register the error handlers and the request middleware on `app`."""
    limiter = RateLimiter(settings.api_rate_limit_count, settings.api_rate_limit_window_seconds)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return error_response("http_error", str(exc.detail), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(
            "validation_error",
            "Request validation failed.",
            422,
            details=jsonable_encoder(exc.errors()),
        )

    @app.exception_handler(NeneBotError)
    async def app_error(_: Request, exc: NeneBotError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("app_error", exc_info=exc, extra={"code": exc.code})
        return error_response(exc.code, exc.message, exc.status_code)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "")
        request_id = incoming_id if _REQUEST_ID_RE.fullmatch(incoming_id) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        client_ip = request.client.host if request.client else "unknown"
        try:
            is_chat = request.url.path.startswith("/v1/chat")
            wait = limiter.retry_after(client_ip) if is_chat else None
            if wait is not None:
                response: Response = error_response(
                    "rate_limited",
                    "Too many requests.",
                    429,
                    headers={"Retry-After": str(math.ceil(wait))},
                )
            else:
                try:
                    response = await call_next(request)
                except Exception:
                    logger.exception("request_failed")
                    response = error_response("internal_error", "Internal server error.", 500)
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "request_completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    "client_ip": client_ip,
                },
            )
            return response
        finally:
            request_id_var.reset(token)
