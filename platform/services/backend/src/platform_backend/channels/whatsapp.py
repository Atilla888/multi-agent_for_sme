"""WhatsApp Cloud API adapter: signature check, payload parsing and outbound sends.

The adapter never interprets message text; it only moves bytes between Meta and the
channel inbox. Every inbound message is untrusted customer data.
"""

import logging
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import httpx
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# The shared types used to live here; they stay importable from this module.
from platform_backend.channels.base import (
    MAX_INBOUND_CHARS,
    NO_EVENTS,
    ChannelAdapter,
    ChannelSendError,
    DeliveryStatus,
    InboundMessage,
    WebhookEvents,
)
from platform_backend.channels.meta import (
    SIGNATURE_HEADER,
    verify_handshake,
    verify_signature,
)

__all__ = [
    "CHANNEL",
    "MAX_INBOUND_CHARS",
    "ChannelSendError",
    "DeliveryStatus",
    "InboundMessage",
    "WebhookEvents",
    "WhatsAppAdapter",
    "WhatsAppClient",
    "WhatsAppSettings",
    "parse_webhook",
    "verify_signature",
]

CHANNEL = "WHATSAPP"
log = logging.getLogger("platform_backend.channels.whatsapp")


class WhatsAppSettings(BaseSettings):
    """Server-only configuration. Tokens never leave the backend process."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    verify_token: str = Field(min_length=8, alias="WHATSAPP_VERIFY_TOKEN")
    app_secret: str = Field(min_length=8, alias="WHATSAPP_APP_SECRET")
    access_token: str = Field(min_length=8, alias="WHATSAPP_ACCESS_TOKEN")
    phone_number_id: str = Field(min_length=1, alias="WHATSAPP_PHONE_NUMBER_ID")
    business_id: UUID = Field(alias="WHATSAPP_BUSINESS_ID")
    graph_version: str = Field(default="v26.0", alias="WHATSAPP_GRAPH_VERSION")
    graph_base_url: str = Field(
        default="https://graph.facebook.com", alias="WHATSAPP_GRAPH_BASE_URL"
    )
    # LOCAL TEST-NUMBER WORKAROUND (not for main): Meta's test-number allow list compares
    # recipients literally, so a number saved as 787... rejects replies to wa_id 777....
    # Format "wa_id:allowlisted,wa_id:allowlisted". Empty (default) = no rewriting.
    test_recipient_map: str = Field(default="", alias="WHATSAPP_TEST_RECIPIENT_MAP")

    def recipient_for(self, wa_id: str) -> str:
        for pair in self.test_recipient_map.split(","):
            source, _, target = pair.strip().partition(":")
            if source.strip() == wa_id and target.strip():
                return target.strip()
        return wa_id


STATUS_MAP = {
    "sent": "PENDING_DELIVERY",
    "delivered": "DELIVERED",
    "read": "DELIVERED",
    "failed": "FAILED",
}


def parse_webhook(payload: Any) -> WebhookEvents:
    """Extract text messages and delivery statuses; anything malformed is skipped."""
    messages: list[tuple[str, InboundMessage]] = []
    statuses: list[tuple[str, DeliveryStatus]] = []
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        return NO_EVENTS
    for entry in payload.get("entry") or []:
        for change in (entry or {}).get("changes") or []:
            value = (change or {}).get("value") or {}
            if (change or {}).get("field") != "messages" or not isinstance(value, dict):
                continue
            phone_number_id = str((value.get("metadata") or {}).get("phone_number_id") or "")
            if not phone_number_id:
                continue
            names = {
                str(contact.get("wa_id")): (contact.get("profile") or {}).get("name")
                for contact in value.get("contacts") or []
                if isinstance(contact, dict) and contact.get("wa_id")
            }
            for raw in value.get("messages") or []:
                if not isinstance(raw, dict):
                    continue
                message_id = raw.get("id")
                sender = raw.get("from")
                if not isinstance(message_id, str) or not isinstance(sender, str):
                    continue
                kind = str(raw.get("type") or "unknown")
                text = None
                if kind == "text":
                    body = (raw.get("text") or {}).get("body")
                    if isinstance(body, str) and body.strip():
                        text = body.strip()[:MAX_INBOUND_CHARS]
                name = names.get(sender)
                messages.append(
                    (
                        phone_number_id,
                        InboundMessage(
                            message_id,
                            sender,
                            str(name)[:120] if isinstance(name, str) else None,
                            text,
                            kind,
                        ),
                    )
                )
            for raw in value.get("statuses") or []:
                if not isinstance(raw, dict):
                    continue
                message_id = raw.get("id")
                mapped = STATUS_MAP.get(str(raw.get("status")))
                if isinstance(message_id, str) and mapped:
                    statuses.append((phone_number_id, DeliveryStatus(message_id, mapped)))
    return WebhookEvents(tuple(messages), tuple(statuses))


class WhatsAppClient:
    def __init__(self, settings: WhatsAppSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=15)

    def send_text(
        self, to: str, text: str, *, reply_to_message_id: str | None = None
    ) -> str:
        """Returns the provider message id. Acceptance is not delivery."""
        url = (
            f"{self._settings.graph_base_url}/{self._settings.graph_version}/"
            f"{self._settings.phone_number_id}/messages"
        )
        body: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": self._settings.recipient_for(to),
            "type": "text",
            "text": {"preview_url": False, "body": text[:4096]},
        }
        if reply_to_message_id:
            body["context"] = {"message_id": reply_to_message_id}
        try:
            response = self._client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {self._settings.access_token}"},
            )
        except httpx.HTTPError as exc:
            log.warning("WhatsApp transport error: %s", exc)
            raise ChannelSendError("WhatsApp transport failed") from exc
        if response.status_code >= 400:
            log.warning(
                "WhatsApp rejected message: HTTP %s %s",
                response.status_code,
                response.text[:300],
            )
            raise ChannelSendError(f"WhatsApp rejected the message ({response.status_code})")
        try:
            message_id = response.json()["messages"][0]["id"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ChannelSendError("WhatsApp returned an unexpected response") from exc
        if not isinstance(message_id, str):
            raise ChannelSendError("WhatsApp returned an unexpected message id")
        return message_id


class WhatsAppAdapter(ChannelAdapter):
    channel = CHANNEL
    slug = "whatsapp"
    supports_handshake = True

    def __init__(self, settings: WhatsAppSettings) -> None:
        self.settings = settings

    @property
    def business_id(self) -> UUID:
        return self.settings.business_id

    def handshake(self, query: Mapping[str, str]) -> str | None:
        return verify_handshake(self.settings.verify_token, query)

    def authenticate(self, headers: Mapping[str, str], body: bytes) -> bool:
        return verify_signature(self.settings.app_secret, body, headers.get(SIGNATURE_HEADER))

    def parse(self, payload: Any) -> WebhookEvents:
        return parse_webhook(payload)

    def build_sender(self) -> "WhatsAppClient":
        return WhatsAppClient(self.settings)
