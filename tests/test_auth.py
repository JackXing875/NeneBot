from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from nenebot.core.auth import extract_api_token, is_valid_token, require_api_token
from nenebot.core.config import settings
from nenebot.core.exceptions import AuthenticationError


def make_request(headers: dict[str, str]) -> Request:
    raw = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    return Request({"type": "http", "headers": raw})


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Authorization": "Bearer abc"}, "abc"),
        ({"Authorization": "bearer  abc "}, "abc"),
        ({"X-API-Key": "abc"}, "abc"),
        ({"Authorization": "Basic abc"}, None),
        ({}, None),
    ],
)
def test_extract_api_token(headers: dict[str, str], expected: str | None) -> None:
    assert extract_api_token(make_request(headers)) == expected


def test_is_valid_token_checks_the_configured_list(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", " one , two ,")

    assert settings.auth_tokens == ["one", "two"]
    assert is_valid_token("two")
    assert not is_valid_token("three")
    assert not is_valid_token(None)
    assert not is_valid_token("")


def test_require_api_token_is_a_no_op_without_tokens(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "")

    asyncio.run(require_api_token(make_request({})))


def test_require_api_token_rejects_missing_tokens(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_tokens", "secret")

    with pytest.raises(AuthenticationError):
        asyncio.run(require_api_token(make_request({})))
    asyncio.run(require_api_token(make_request({"Authorization": "Bearer secret"})))
