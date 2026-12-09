"""Telegram Bot API adapter: webhook secret check, update parsing and outbound sends.

Mirrors the WhatsApp adapter: it never interprets message text, it only moves bytes
between Telegram and the channel inbox. Every inbound message is untrusted customer data.
"""

import hmac
import logging
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import httpx
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_backend.channels.base import (
    MAX_INBOUND_CHARS,
    NO_EVENTS,
    ChannelAdapter,
    ChannelSendError,
    InboundMessage,
    WebhookEvents,
)

CHANNEL = "TELEGRAM"
SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"  # noqa: S105 - a header name
log = logging.getLogger("platform_backend.channels.telegram")
# The Bot API puts the bot token in the request path; channels.base holds the httpx
# logger at WARNING so request URLs are never logged.

NON_TEXT_KINDS = (
    "photo",
    "sticker",
    "voice",
    "audio",
    "video",
    "video_note",
    "document",
    "animation",
    "location",
    "contact",
    "poll",
)


class TelegramSettings(BaseSettings):
    """Server-only configuration. The bot token never leaves the backend process."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    bot_token: str = Field(min_length=20, alias="TELEGRAM_BOT_TOKEN")
    webhook_secret: str = Field(min_length=16, alias="TELEGRAM_WEBHOOK_SECRET")
    business_id: UUID = Field(
        validation_alias=AliasChoices("TELEGRAM_BUSINESS_ID", "WHATSAPP_BUSINESS_ID")
    )
    api_base_url: str = Field(default="https://api.telegram.org", alias="TELEGRAM_API_BASE_URL")

    @property
    def bot_id(self) -> str:
        """The numeric bot id is the token prefix; it identifies the integration row."""
        return self.bot_token.split(":", 1)[0]


def verify_secret(expected: str, header: str | None) -> bool:
    """Telegram echoes the secret_token given to setWebhook in every webhook call."""
    if not header:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), header.encode("utf-8"))


def message_key(chat_id: int | str, message_id: int | str) -> str:
    """Telegram message ids are only unique per chat, so the provider id carries both."""
    return f"{chat_id}:{message_id}"


def split_message_key(key: str) -> tuple[str, int] | None:
    chat_id, _, message_id = key.partition(":")
    if not chat_id or not message_id.isdigit():
        return None
    return chat_id, int(message_id)


def parse_update(payload: Any) -> InboundMessage | None:
    """Extract one private-chat customer message; groups, bots and other updates are skipped."""
    if not isinstance(payload, dict):
        return None
    raw = payload.get("message")
    if not isinstance(raw, dict):
        return None
    chat = raw.get("chat") or {}
    sender = raw.get("from") or {}
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return None
    if chat.get("type") != "private" or sender.get("is_bot"):
        return None
    chat_id = chat.get("id")
    message_id = raw.get("message_id")
    if not isinstance(chat_id, int) or not isinstance(message_id, int):
        return None

    text = None
    kind = "unknown"
    body = raw.get("text")
    if isinstance(body, str):
        kind = "text"
        if body.strip():
            text = body.strip()[:MAX_INBOUND_CHARS]
    else:
        kind = next((item for item in NON_TEXT_KINDS if item in raw), "unknown")

    name_parts = [sender.get("first_name"), sender.get("last_name")]
    name = " ".join(part for part in name_parts if isinstance(part, str) and part.strip())
    if not name and isinstance(sender.get("username"), str):
        name = "@" + sender["username"]

    return InboundMessage(
        message_key(chat_id, message_id),
        str(chat_id),
        name[:120] or None,
        text,
        kind,
    )


class TelegramClient:
    # A successful sendMessage means Telegram accepted it into the chat; there are no
    # later delivery receipts for bots, so the inbox can mark it delivered right away.
    confirms_delivery = True

    def __init__(self, settings: TelegramSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=15)

    def _call(self, method: str, body: dict[str, Any]) -> Any:
        url = f"{self._settings.api_base_url}/bot{self._settings.bot_token}/{method}"
        try:
            response = self._client.post(url, json=body)
        except httpx.HTTPError as exc:
            # Never log the exception text: it contains the URL, and the URL the token.
            log.warning("Telegram transport error on %s", method)
            raise ChannelSendError("Telegram transport failed") from exc
        try:
            data = response.json()
        except ValueError as exc:
            raise ChannelSendError("Telegram returned an unexpected response") from exc
        if response.status_code >= 400 or not isinstance(data, dict) or not data.get("ok"):
            description = data.get("description") if isinstance(data, dict) else None
            log.warning(
                "Telegram rejected %s: HTTP %s %s",
                method,
                response.status_code,
                str(description)[:300],
            )
            raise ChannelSendError(f"Telegram rejected the request ({response.status_code})")
        return data.get("result")

    def send_text(
        self, to: str, text: str, *, reply_to_message_id: str | None = None
    ) -> str:
        """Returns the provider message key (chat_id:message_id)."""
        body: dict[str, Any] = {"chat_id": to, "text": text[:4096]}
        reply = split_message_key(reply_to_message_id) if reply_to_message_id else None
        if reply is not None:
            body["reply_parameters"] = {
                "message_id": reply[1],
                "allow_sending_without_reply": True,
            }
        result = self._call("sendMessage", body)
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if not isinstance(message_id, int):
            raise ChannelSendError("Telegram returned an unexpected message id")
        return message_key(to, message_id)

    def edit_text(self, provider_message_id: str, text: str) -> None:
        """Edit a message the bot already sent, in place, in the customer's chat."""
        parts = split_message_key(provider_message_id)
        if parts is None:
            raise ChannelSendError("Unknown Telegram message reference")
        chat_id, message_id = parts
        self._call(
            "editMessageText",
            {"chat_id": chat_id, "message_id": message_id, "text": text[:4096]},
        )


class TelegramAdapter(ChannelAdapter):
    channel = CHANNEL
    slug = "telegram"
    auth_failure_code = "INVALID_SECRET"

    def __init__(self, settings: TelegramSettings) -> None:
        self.settings = settings

    @property
    def business_id(self) -> UUID:
        return self.settings.business_id

    def authenticate(self, headers: Mapping[str, str], body: bytes) -> bool:
        return verify_secret(self.settings.webhook_secret, headers.get(SECRET_HEADER))

    def parse(self, payload: Any) -> WebhookEvents:
        message = parse_update(payload)
        if message is None:
            return NO_EVENTS
        # One bot is one integration; its numeric id is the provider account id.
        return WebhookEvents(((self.settings.bot_id, message),), ())

    def acknowledgement(self, events: WebhookEvents) -> dict[str, Any]:
        return {"accepted": len(events.messages)}

    def build_sender(self) -> TelegramClient:
        return TelegramClient(self.settings)
