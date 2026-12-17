"""Small Telegram Bot API client for operational and news alerts."""
from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger("bot.notifications")


class TelegramNotifier:
    """Deliver plain-text Telegram messages without exposing bot tokens in logs."""

    def __init__(
        self,
        token: str | None = None,
        chat_id: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        self.transport = transport

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.chat_id)

    async def send(self, message: str) -> bool:
        if not self.enabled:
            logger.warning("Telegram alert not delivered: credentials are not configured")
            return False
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=10, transport=self.transport) as client:
                response = await client.post(
                    url,
                    json={
                        "chat_id": self.chat_id,
                        "text": message[:4000],
                        "disable_web_page_preview": True,
                    },
                )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or payload.get("ok") is not True:
                    logger.error("Telegram alert rejected by Bot API")
                    return False
                return True
        except (httpx.HTTPError, ValueError) as exc:
            # Never log the request URL: it contains the bot token.
            logger.error("Telegram alert delivery failed (%s)", type(exc).__name__)
            return False
