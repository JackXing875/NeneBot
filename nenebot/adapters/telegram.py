"""Telegram adapter: long polling (`nenebot telegram`) or webhook (via the API)."""

import asyncio
import logging
import textwrap
import time
from dataclasses import dataclass
from secrets import compare_digest
from typing import Any, cast

import httpx
from fastapi import HTTPException

from nenebot.character import load_character
from nenebot.core.config import settings
from nenebot.core.logger import setup_logging
from nenebot.runtime import RuntimeServices, build_runtime_services
from nenebot.services.chat_orchestrator import generate_chat_turn

logger = logging.getLogger(__name__)

_POLL_RETRY_SECONDS = 5
_MAX_MESSAGE_LENGTH = 4000  # Telegram refuses more than 4096 characters


@dataclass
class TelegramMessage:
    """Normalized Telegram message payload."""

    chat_id: int
    message_id: int
    text: str
    session_id: str


class TelegramBotAPI:
    """Thin Telegram Bot API client built on httpx."""

    def __init__(self, token: str) -> None:
        self.base_url = f"https://api.telegram.org/bot{token}"

    async def _call(self, method: str, payload: dict[str, Any], timeout: int = 30) -> Any:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{self.base_url}/{method}", json=payload)
        if not response.is_success:  # raise_for_status() would log the URL, and so the token
            raise httpx.HTTPError(f"{method}: {response} {response.text}")
        return response.json()["result"]

    async def get_updates(self, offset: int | None, timeout: int) -> list[dict[str, Any]]:
        payload = {"timeout": timeout} if offset is None else {"timeout": timeout, "offset": offset}
        return cast("list[dict[str, Any]]", await self._call("getUpdates", payload, timeout + 10))

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
    ) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id}
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = reply_to_message_id
        for part in textwrap.wrap(text, _MAX_MESSAGE_LENGTH, replace_whitespace=False):
            await self._call("sendMessage", {**payload, "text": part})

    async def set_webhook(self, url: str, secret_token: str | None = None) -> None:
        payload = {"url": url}
        if secret_token:
            payload["secret_token"] = secret_token
        await self._call("setWebhook", payload)

    async def delete_webhook(self) -> None:
        await self._call("deleteWebhook", {})


class TelegramBotRunner:
    """Poll Telegram updates and route text messages to the chat core."""

    def __init__(self, api: TelegramBotAPI, services: RuntimeServices) -> None:
        self.api = api
        self.services = services
        self.top_k = settings.telegram_top_k

    async def handle_update(self, update: dict[str, Any]) -> bool:
        message = self._extract_message(update)
        if message is None:
            return False

        reply = self._handle_command(message) or await self._chat(message)
        await self.api.send_message(message.chat_id, reply, reply_to_message_id=message.message_id)
        return True

    async def _chat(self, message: TelegramMessage) -> str:
        """Return the character's reply, or its error message if the LLM fails."""
        started = time.perf_counter()
        try:
            result = await generate_chat_turn(
                query=message.text,
                session_id=message.session_id,
                top_k=self.top_k,
                rag=self.services.rag_pipeline,
                llm=self.services.llm_client,
                sessions=self.services.session_store,
            )
        except Exception:
            logger.exception("telegram_chat_failed", extra={"session_id": message.session_id})
            return self.services.character.messages.error
        logger.info(
            "telegram_chat_completed",
            extra={
                "query_length": len(message.text),
                "retrieved_count": len(result.contexts),
                "output_chars": len(result.reply),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return result.reply

    async def run_forever(self) -> None:
        """Start polling Telegram updates until interrupted."""
        offset: int | None = None
        logger.info("Telegram bot polling started.")
        while True:
            try:
                updates = await self.api.get_updates(offset, settings.telegram_poll_timeout)
            except httpx.HTTPError as exc:
                logger.warning("telegram_poll_failed: %s", exc)
                await asyncio.sleep(_POLL_RETRY_SECONDS)
                continue
            for update in updates:
                offset = int(update["update_id"]) + 1
                try:
                    await self.handle_update(update)
                except Exception:
                    logger.exception("telegram_update_failed")

    @staticmethod
    def _extract_message(update: dict[str, Any]) -> TelegramMessage | None:
        message = update.get("message")
        if not isinstance(message, dict):
            return None

        text = message.get("text")
        chat = message.get("chat")
        if not isinstance(text, str) or not isinstance(chat, dict):
            return None

        chat_id = chat.get("id")
        message_id = message.get("message_id")
        if not isinstance(chat_id, int) or not isinstance(message_id, int):
            return None

        return TelegramMessage(
            chat_id=chat_id,
            message_id=message_id,
            text=text.strip(),
            session_id=f"telegram:{chat_id}",
        )

    def _handle_command(self, message: TelegramMessage) -> str | None:
        if not message.text.startswith("/"):
            return None

        command = message.text.split()[0].split("@")[0].lower()
        character = self.services.character
        locale = character.locale

        if command == "/start":
            return locale.telegram_start.format(greeting=character.greeting)
        if command == "/help":
            return locale.telegram_help
        if command == "/reset":
            self.services.session_store.clear(message.session_id)
            return locale.telegram_reset
        if command == "/model":
            llm = self.services.llm_client
            return locale.telegram_model.format(provider=llm.provider_name, model=llm.model_name)

        return locale.telegram_unknown


def validate_telegram_webhook_secret(header_secret: str | None) -> None:
    """Validate Telegram's webhook secret token header when configured."""
    expected = settings.telegram_webhook_secret
    if not expected:
        return
    if not compare_digest((header_secret or "").encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")


async def configure_telegram_delivery(api: TelegramBotAPI) -> None:
    """Configure Telegram delivery mode based on settings."""
    mode = settings.telegram_mode.lower()
    if mode == "webhook":
        if not settings.telegram_public_base_url:
            raise RuntimeError("TELEGRAM_PUBLIC_BASE_URL is required when TELEGRAM_MODE=webhook.")
        webhook_url = settings.telegram_public_base_url.rstrip("/") + settings.telegram_webhook_path
        await api.set_webhook(webhook_url, settings.telegram_webhook_secret)
        logger.info("telegram_delivery_configured", extra={"mode": "webhook"})
        return

    await api.delete_webhook()
    logger.info("telegram_delivery_configured", extra={"mode": "polling"})


async def main() -> None:
    """CLI entrypoint for the Telegram polling bot."""
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required to run the Telegram adapter.")

    setup_logging(settings.log_level)
    services = build_runtime_services(load_character())
    api = TelegramBotAPI(settings.telegram_bot_token)
    await configure_telegram_delivery(api)
    runner = TelegramBotRunner(api=api, services=services)
    await runner.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
