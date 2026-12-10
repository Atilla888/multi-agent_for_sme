"""Instagram Direct adapter (Instagram API with Instagram Login): payload parsing and sends.

Webhook: object "instagram"; entry.id and recipient.id are the shop's account id, sender.id
is the customer's Instagram-scoped id. Messages the shop itself sent come back with
message.is_echo and are skipped. Signatures are checked like WhatsApp (X-Hub-Signature-256,
HMAC-SHA256 under the app secret). Replies: POST graph.instagram.com/<version>/<IG_ID>/messages.
"""

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from platform_backend.channels.whatsapp import ChannelSendError, InboundMessage

CHANNEL = "INSTAGRAM"
GRAPH_BASE_URL = "https://graph.instagram.com"
GRAPH_VERSION = "v27.0"
MAX_INBOUND_CHARS = 2000
MAX_OUTBOUND_CHARS = 1000  # Meta: text up to 1000 bytes; trimmed by characters, then bytes.
log = logging.getLogger("platform_backend.channels.instagram")


def parse_webhook(payload: Any) -> tuple[tuple[str, InboundMessage], ...]:
    """(account id, message) pairs for customer DMs; echoes, deletions and the rest are skipped."""
    if not isinstance(payload, dict) or payload.get("object") != "instagram":
        return ()
    found: list[tuple[str, InboundMessage]] = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        account_id = str(entry.get("id") or "")
        for event in entry.get("messaging") or []:
            if not isinstance(event, dict):
                continue
            message = event.get("message")
            sender = (event.get("sender") or {}).get("id")
            if not isinstance(message, dict) or not sender or not account_id:
                continue
            if message.get("is_echo") or message.get("is_deleted") or str(sender) == account_id:
                continue
            mid = message.get("mid")
            if not isinstance(mid, str) or not mid:
                continue
            body = message.get("text")
            text = (
                body.strip()[:MAX_INBOUND_CHARS] if isinstance(body, str) and body.strip() else None
            )
            kind = "text" if text else ("attachment" if message.get("attachments") else "unknown")
            found.append((account_id, InboundMessage(mid, str(sender), None, text, kind)))
    return tuple(found)


def _clip(text: str) -> str:
    clipped = text[:MAX_OUTBOUND_CHARS]
    while len(clipped.encode("utf-8")) > MAX_OUTBOUND_CHARS:
        clipped = clipped[:-1]
    return clipped


@dataclass(frozen=True)
class InstagramAccount:
    account_id: str
    username: str | None


class InstagramClient:
    def __init__(
        self,
        account_id: str,
        access_token: str,
        client: httpx.Client | None = None,
        base_url: str = GRAPH_BASE_URL,
    ) -> None:
        self._account_id = account_id
        self._token = access_token
        self._client = client or httpx.Client(timeout=15)
        self._base = f"{base_url}/{GRAPH_VERSION}"

    def send_text(self, to: str, text: str, *, reply_to_message_id: str | None = None) -> str:
        """Instagram has no quoted replies through this API; reply_to is ignored."""
        try:
            response = self._client.post(
                f"{self._base}/{self._account_id}/messages",
                json={"recipient": {"id": to}, "message": {"text": _clip(text)}},
                headers={"Authorization": f"Bearer {self._token}"},
            )
        except httpx.HTTPError as exc:
            log.warning("Instagram transport error")
            raise ChannelSendError("Instagram transport failed") from exc
        if response.status_code >= 400:
            log.warning(
                "Instagram rejected message: HTTP %s %s", response.status_code, response.text[:300]
            )
            raise ChannelSendError(f"Instagram rejected the message ({response.status_code})")
        try:
            message_id = response.json()["message_id"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ChannelSendError("Instagram returned an unexpected response") from exc
        if not isinstance(message_id, str):
            raise ChannelSendError("Instagram returned an unexpected message id")
        return message_id
