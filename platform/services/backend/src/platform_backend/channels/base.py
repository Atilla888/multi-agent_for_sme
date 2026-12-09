"""The messenger-agnostic adapter contract every customer channel implements.

An adapter only moves bytes between a messenger and the channel inbox: it proves a
webhook call is authentic, turns the payload into neutral events, and sends text back.
It never interprets message text; every inbound message is untrusted customer data.
The inbox (persistence, agent run, customer wording) is the same for every channel.
"""

import logging
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

MAX_INBOUND_CHARS = 2000
MAX_NAME_CHARS = 120
MAX_BODY_BYTES = 256 * 1024

# Some messenger APIs put a token in the request path or query; httpx logs request URLs
# at INFO, so its logger is held at WARNING for the whole channel layer.
logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass(frozen=True)
class InboundMessage:
    provider_message_id: str
    external_user_id: str
    display_name: str | None
    text: str | None
    """None when the message is not plain text (image, audio, sticker...)."""
    message_type: str


@dataclass(frozen=True)
class DeliveryStatus:
    provider_message_id: str
    status: str
    """One of the inbox message statuses: PENDING_DELIVERY, DELIVERED or FAILED."""


@dataclass(frozen=True)
class WebhookEvents:
    messages: tuple[tuple[str, InboundMessage], ...]
    """(provider account id, message) pairs; the account id selects the integration row."""
    statuses: tuple[tuple[str, DeliveryStatus], ...]


NO_EVENTS = WebhookEvents((), ())


class ChannelSendError(Exception):
    """Outbound delivery failed; the business effect behind the message is unchanged."""


class ChannelSender(Protocol):
    """Outbound side of a channel. ``confirms_delivery`` and ``edit_text`` are optional.

    A sender whose ``confirms_delivery`` is true reports acceptance as delivery (the
    messenger sends no later receipts); one with ``edit_text`` can rewrite a sent message.
    """

    def send_text(self, to: str, text: str, *, reply_to_message_id: str | None = None) -> str:
        """Send text to the customer; returns the provider message id. Raises ChannelSendError."""
        ...


class ChannelAdapter(ABC):
    """One messenger. Subclasses set ``channel`` and ``slug`` and implement the hooks."""

    channel: str
    """Channel name stored on integrations and customer identities (e.g. ``WHATSAPP``)."""
    slug: str
    """Path segment of the webhook URL: ``/webhooks/<slug>``."""
    auth_failure_code = "INVALID_SIGNATURE"
    supports_handshake = False
    """True when the messenger verifies the webhook URL with a GET challenge."""

    @property
    @abstractmethod
    def business_id(self) -> UUID:
        """The business whose inbox this channel feeds."""

    def handshake(self, query: Mapping[str, str]) -> str | None:
        """Answer a GET verification request: the text to echo, or None to refuse."""
        return None

    @abstractmethod
    def authenticate(self, headers: Mapping[str, str], body: bytes) -> bool:
        """True when the raw request provably comes from the messenger.

        ``headers`` must be case-insensitive (Starlette's are). Compare secrets in
        constant time and never log them.
        """

    @abstractmethod
    def parse(self, payload: Any) -> WebhookEvents:
        """Neutral events from a decoded JSON payload; anything malformed is skipped."""

    @abstractmethod
    def build_sender(self) -> ChannelSender:
        """A client for outbound messages. Built once per configured inbox."""

    def acknowledgement(self, events: WebhookEvents) -> dict[str, Any]:
        """Body of the 200 response; messengers retry anything but 2xx."""
        return {"accepted": {"messages": len(events.messages), "statuses": len(events.statuses)}}


def clip_text(value: Any) -> str | None:
    """Stripped, length-bounded text, or None when the value is not usable text."""
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:MAX_INBOUND_CHARS]


def clip_name(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:MAX_NAME_CHARS]
