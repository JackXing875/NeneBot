"""Telegram adapter: long polling (`nenebot telegram`) or webhook (via the API)."""

import asyncio
import logging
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

    async def get_updates(self, offset: int | None, timeout: int) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"timeout": timeout}
        if offset is not None:
            params["offset"] = offset

        async with httpx.AsyncClient(timeout=timeout + 10) as client:
            response = await client.get(f"{self.base_url}/getUpdates", params=params)
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            return cast("list[dict[str, Any]]", payload.get("result", []))

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
        }
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = reply_to_message_id

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(f"{self.base_url}/sendMessage", json=payload)
            response.raise_for_status()

    async def set_webhook(self, url: str, secret_token: str | None = None) -> None:
        payload: dict[str, Any] = {"url": url}
        if secret_token:
            payload["secret_token"] = secret_token

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(f"{self.base_url}/setWebhook", json=payload)
            response.raise_for_status()

    async def delete_webhook(self) -> None:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(f"{self.base_url}/deleteWebhook", json={})
            response.raise_for_status()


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

        started = time.perf_counter()
        command_reply = self._handle_command(message)
        if command_reply is not None:
            await self.api.send_message(
                message.chat_id,
                command_reply,
                reply_to_message_id=message.message_id,
            )
            return True

        result = await generate_chat_turn(
            query=message.text,
            session_id=message.session_id,
            top_k=self.top_k,
            rag=self.services.rag_pipeline,
            llm=self.services.llm_client,
            sessions=self.services.session_store,
        )
        await self.api.send_message(
            message.chat_id,
            result.reply,
            reply_to_message_id=message.message_id,
        )
        logger.info(
            "telegram_reply_sent",
            extra={
                "query_length": len(message.text),
                "retrieved_count": len(result.contexts),
                "output_chars": len(result.reply),
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return True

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
