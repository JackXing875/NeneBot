"""Optional bearer-token protection for the chat API."""

from __future__ import annotations

from secrets import compare_digest

from fastapi import Request

from nenebot.core.config import settings
from nenebot.core.exceptions import AuthenticationError


def extract_api_token(request: Request) -> str | None:
    """Read `Authorization: Bearer <token>` or `X-API-Key: <token>`."""
    authorization = request.headers.get("Authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return request.headers.get("X-API-Key", "").strip() or None


def is_valid_token(token: str | None) -> bool:
    if not token:
        return False
    supplied = token.encode()
    return any(compare_digest(supplied, known.encode()) for known in settings.auth_tokens)


async def require_api_token(request: Request) -> None:
    """FastAPI dependency: a no-op unless `API_AUTH_TOKENS` is set."""
    if settings.auth_tokens and not is_valid_token(extract_api_token(request)):
        raise AuthenticationError()
