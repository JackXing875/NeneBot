import asyncio

import httpx
import pytest
from fastapi import HTTPException

from nenebot.adapters.telegram import (
    TelegramBotAPI,
    TelegramBotRunner,
    configure_telegram_delivery,
    validate_telegram_webhook_secret,
)
from nenebot.character import Character
from nenebot.runtime import RuntimeServices
from nenebot.services.session_store import InMemorySessionStore
from tests.fakes import FakeLLMClient, FakeRAGPipeline


class FakeTelegramAPI:
    def __init__(self) -> None:
        self.sent_messages: list[dict[str, object]] = []
        self.webhook_calls: list[dict[str, object]] = []
        self.delete_webhook_calls = 0

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
    ) -> None:
        self.sent_messages.append(
            {
                "chat_id": chat_id,
                "text": text,
                "reply_to_message_id": reply_to_message_id,
            }
        )

    async def set_webhook(self, url: str, secret_token: str | None = None) -> None:
        self.webhook_calls.append({"url": url, "secret_token": secret_token})

    async def delete_webhook(self) -> None:
        self.delete_webhook_calls += 1


def build_services(character: Character) -> RuntimeServices:
    return RuntimeServices(
        rag_pipeline=FakeRAGPipeline(character),
        llm_client=FakeLLMClient(),
        session_store=InMemorySessionStore(),
    )


def test_extract_message_returns_normalized_payload() -> None:
    update = {
        "update_id": 1,
        "message": {
            "message_id": 42,
            "text": " 你好 ",
            "chat": {"id": 123456},
        },
    }

    message = TelegramBotRunner._extract_message(update)

    assert message is not None
    assert message.chat_id == 123456
    assert message.message_id == 42
    assert message.text == "你好"
    assert message.session_id == "telegram:123456"


def test_extract_message_ignores_non_text_updates() -> None:
    update = {
        "update_id": 1,
        "message": {
            "message_id": 42,
            "chat": {"id": 123456},
            "photo": [{"file_id": "abc"}],
        },
    }

    assert TelegramBotRunner._extract_message(update) is None


def test_reset_command_clears_session_and_replies(make_character) -> None:
    api = FakeTelegramAPI()
    services = build_services(make_character())
    services.session_store.add_turn("telegram:123456", "u", "a")
    runner = TelegramBotRunner(api=api, services=services)

    update = {
        "update_id": 1,
        "message": {
            "message_id": 99,
            "text": "/reset",
            "chat": {"id": 123456},
        },
    }

    handled = asyncio.run(runner.handle_update(update))

    assert handled is True
    assert services.session_store.get_history("telegram:123456") == []
    assert api.sent_messages[0]["chat_id"] == 123456
    assert api.sent_messages[0]["reply_to_message_id"] == 99


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("zh", ["你来啦？\n\n直接和我聊天", "使用说明", "当前模型：fake-model", "暂时不支持"]),
        ("en", ["你来啦？\n\nJust send me", "How to use", "Model: fake-model", "I don't know"]),
        ("ja", ["你来啦？\n\nそのまま", "使い方", "モデル：fake-model", "対応していません"]),
    ],
)
def test_builtin_commands_reply_without_llm_call(make_character, language, expected) -> None:
    api = FakeTelegramAPI()
    services = build_services(make_character(language=language))
    runner = TelegramBotRunner(api=api, services=services)

    for command in ("/start", "/help", "/model", "/dance"):
        update = {
            "update_id": 1,
            "message": {
                "message_id": 99,
                "text": command,
                "chat": {"id": 123456},
            },
        }
        handled = asyncio.run(runner.handle_update(update))
        assert handled is True

    for sent, text in zip(api.sent_messages, expected, strict=True):
        assert text in str(sent["text"])
    assert services.llm_client.calls == []  # type: ignore[attr-defined]


def test_the_user_is_told_when_the_llm_fails(make_character) -> None:
    api = FakeTelegramAPI()
    services = build_services(make_character())
    services.llm_client = FakeLLMClient([], fail_with=RuntimeError("boom"))
    runner = TelegramBotRunner(api=api, services=services)
    update = {"message": {"message_id": 99, "text": "你好", "chat": {"id": 123456}}}

    assert asyncio.run(runner.handle_update(update)) is True

    [message] = api.sent_messages
    assert message["text"] == services.character.messages.error
    assert "你好" not in str(services.session_store.get_history("telegram:123456"))


def test_long_replies_are_sent_in_parts_that_telegram_accepts(monkeypatch) -> None:
    sent: list[dict[str, object]] = []

    async def post(self, url, json) -> httpx.Response:
        sent.append(json)
        return httpx.Response(200, json={"result": {}})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    text = "从前有一只猫😺\n" * 700

    asyncio.run(TelegramBotAPI("token").send_message(1, text, reply_to_message_id=2))

    parts = [str(message["text"]) for message in sent]
    assert "\n".join(parts) == text.strip()
    assert max(map(len, parts)) <= 4096
    assert all(message["reply_to_message_id"] == 2 for message in sent)


def test_errors_from_telegram_do_not_show_the_token(monkeypatch) -> None:
    async def post(self, url, json) -> httpx.Response:
        return httpx.Response(429, text="retry after 7", request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)

    with pytest.raises(httpx.HTTPError, match="retry after 7") as excinfo:
        asyncio.run(TelegramBotAPI("SECRET").delete_webhook())

    assert "SECRET" not in str(excinfo.value)


def test_validate_telegram_webhook_secret_allows_matching_secret(monkeypatch) -> None:
    monkeypatch.setattr("nenebot.adapters.telegram.settings.telegram_webhook_secret", "secret-123")
    validate_telegram_webhook_secret("secret-123")


def test_validate_telegram_webhook_secret_rejects_invalid_secret(monkeypatch) -> None:
    monkeypatch.setattr("nenebot.adapters.telegram.settings.telegram_webhook_secret", "secret-123")
    with pytest.raises(HTTPException):
        validate_telegram_webhook_secret("wrong")


def test_configure_telegram_delivery_for_polling_deletes_webhook(monkeypatch) -> None:
    api = FakeTelegramAPI()
    monkeypatch.setattr("nenebot.adapters.telegram.settings.telegram_mode", "polling")

    asyncio.run(configure_telegram_delivery(api))

    assert api.delete_webhook_calls == 1


def test_configure_telegram_delivery_for_webhook_sets_webhook(monkeypatch) -> None:
    api = FakeTelegramAPI()
    monkeypatch.setattr("nenebot.adapters.telegram.settings.telegram_mode", "webhook")
    monkeypatch.setattr(
        "nenebot.adapters.telegram.settings.telegram_public_base_url",
        "https://example.com",
    )
    monkeypatch.setattr(
        "nenebot.adapters.telegram.settings.telegram_webhook_path", "/telegram/webhook"
    )
    monkeypatch.setattr("nenebot.adapters.telegram.settings.telegram_webhook_secret", "secret-123")

    asyncio.run(configure_telegram_delivery(api))

    assert api.webhook_calls == [
        {
            "url": "https://example.com/telegram/webhook",
            "secret_token": "secret-123",
        }
    ]
