"""Instagram Direct adapter over Meta's messaging webhooks and Send API.

Webhooks arrive as ``object: "instagram"`` with ``entry[].messaging[]`` events, signed
like every Meta webhook (``X-Hub-Signature-256``). Replies go to
``POST /<sender node>/messages`` on the Graph API with the token in the Authorization
header, never in the URL. While the Meta app is in development mode only Instagram
accounts that hold a role on the app (testers) can message the business; that needs no
code here, only app setup (see docs/ADDING_A_MESSENGER.md).
"""

import logging
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import httpx
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from platform_backend.channels.base import (
    NO_EVENTS,
    ChannelAdapter,
    ChannelSendError,
    DeliveryStatus,
    InboundMessage,
    WebhookEvents,
    clip_text,
)
from platform_backend.channels.meta import SIGNATURE_HEADER, verify_handshake, verify_signature

CHANNEL = "INSTAGRAM"
MAX_OUTBOUND_CHARS = 1000  # Instagram caps a text message at 1000 bytes; see _clip_bytes.
log = logging.getLogger("platform_backend.channels.instagram")


class InstagramSettings(BaseSettings):
    """Server-only configuration. The access token never leaves the backend process."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    verify_token: str = Field(min_length=8, alias="INSTAGRAM_VERIFY_TOKEN")
    app_secret: str = Field(min_length=8, alias="INSTAGRAM_APP_SECRET")
    access_token: str = Field(min_length=8, alias="INSTAGRAM_ACCESS_TOKEN")
    account_id: str = Field(min_length=1, alias="INSTAGRAM_ACCOUNT_ID")
    """The Instagram professional account id: ``entry[].id`` in webhooks."""
    business_id: UUID = Field(
        validation_alias=AliasChoices("INSTAGRAM_BUSINESS_ID", "WHATSAPP_BUSINESS_ID")
    )
    sender_node: str = Field(default="me", alias="INSTAGRAM_SENDER_NODE")
    """Graph node that sends: ``me`` (or the Page id) with a Page token on graph.facebook.com,
    or the Instagram account id with an Instagram-login token on graph.instagram.com."""
    graph_version: str = Field(default="v26.0", alias="INSTAGRAM_GRAPH_VERSION")
    graph_base_url: str = Field(
        default="https://graph.facebook.com", alias="INSTAGRAM_GRAPH_BASE_URL"
    )


def _attachment_kind(message: Mapping[str, Any]) -> str:
    attachments = message.get("attachments")
    if isinstance(attachments, list) and attachments and isinstance(attachments[0], dict):
        return str(attachments[0].get("type") or "attachment")
    if message.get("is_unsupported"):
        return "unsupported"
    return "unknown"


def parse_webhook(payload: Any) -> WebhookEvents:
    """Customer messages and read receipts; echoes, deletions and other events are skipped."""
    if not isinstance(payload, dict) or payload.get("object") != "instagram":
        return NO_EVENTS
    messages: list[tuple[str, InboundMessage]] = []
    statuses: list[tuple[str, DeliveryStatus]] = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for event in entry.get("messaging") or []:
            if not isinstance(event, dict):
                continue
            sender = (event.get("sender") or {}).get("id")
            recipient = (event.get("recipient") or {}).get("id")
            account_id = str(entry.get("id") or recipient or "")
            if not account_id or not isinstance(sender, str) or not sender:
                continue
            message = event.get("message")
            if isinstance(message, dict):
                inbound = _inbound(sender, account_id, message)
                if inbound is not None:
                    messages.append((account_id, inbound))
                continue
            read = event.get("read")
            if isinstance(read, dict) and isinstance(read.get("mid"), str):
                # Instagram has no separate delivery receipt; "seen" proves delivery.
                statuses.append((account_id, DeliveryStatus(read["mid"], "DELIVERED")))
    return WebhookEvents(tuple(messages), tuple(statuses))


def _inbound(sender: str, account_id: str, message: Mapping[str, Any]) -> InboundMessage | None:
    mid = message.get("mid")
    if not isinstance(mid, str) or not mid:
        return None
    # Echoes are our own replies; is_self is a test DM the account sent itself.
    if message.get("is_echo") or message.get("is_self") or message.get("is_deleted"):
        return None
    if sender == account_id:
        return None
    text = clip_text(message.get("text"))
    if text is not None:
        return InboundMessage(mid, sender, None, text, "text")
    # Webhooks carry only the IGSID; the profile name needs a separate, rate-limited call.
    return InboundMessage(mid, sender, None, None, _attachment_kind(message))


def _clip_bytes(text: str, limit: int = MAX_OUTBOUND_CHARS) -> str:
    """Cut to at most ``limit`` UTF-8 bytes without splitting a character."""
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode("utf-8", errors="ignore")


class InstagramClient:
    # The Send API acknowledges acceptance; delivery shows up later as a read receipt.
    confirms_delivery = False

    def __init__(self, settings: InstagramSettings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=15)

    def send_text(self, to: str, text: str, *, reply_to_message_id: str | None = None) -> str:
        """Returns the provider message id (mid). Instagram has no quoted reply for bots,
        so ``reply_to_message_id`` is accepted for interface parity and ignored."""
        url = (
            f"{self._settings.graph_base_url}/{self._settings.graph_version}/"
            f"{self._settings.sender_node}/messages"
        )
        body = {"recipient": {"id": to}, "message": {"text": _clip_bytes(text)}}
        try:
            response = self._client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {self._settings.access_token}"},
            )
        except httpx.HTTPError as exc:
            log.warning("Instagram transport error: %s", type(exc).__name__)
            raise ChannelSendError("Instagram transport failed") from exc
        if response.status_code >= 400:
            log.warning(
                "Instagram rejected message: HTTP %s %s",
                response.status_code,
                _error_summary(response),
            )
            raise ChannelSendError(f"Instagram rejected the message ({response.status_code})")
        try:
            message_id = response.json()["message_id"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ChannelSendError("Instagram returned an unexpected response") from exc
        if not isinstance(message_id, str) or not message_id:
            raise ChannelSendError("Instagram returned an unexpected message id")
        return message_id


def _error_summary(response: httpx.Response) -> str:
    """Meta's error code and type only; the message text can echo request details."""
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        return ""
    if not isinstance(error, dict):
        return ""
    return f"code={error.get('code')} type={str(error.get('type'))[:60]}"


class InstagramAdapter(ChannelAdapter):
    channel = CHANNEL
    slug = "instagram"
    supports_handshake = True

    def __init__(self, settings: InstagramSettings) -> None:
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

    def build_sender(self) -> InstagramClient:
        return InstagramClient(self.settings)
