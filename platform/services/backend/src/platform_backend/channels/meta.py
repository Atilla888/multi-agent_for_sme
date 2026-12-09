"""Webhook checks shared by Meta's messengers (WhatsApp Cloud API, Instagram, Messenger)."""

import hashlib
import hmac
from collections.abc import Mapping

SIGNATURE_HEADER = "X-Hub-Signature-256"
MAX_CHALLENGE_CHARS = 256


def verify_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Meta signs the raw body with HMAC-SHA256 under the app secret."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256=") :])


def verify_handshake(verify_token: str, query: Mapping[str, str]) -> str | None:
    """Meta's subscription check: echo hub.challenge when hub.verify_token matches."""
    token = query.get("hub.verify_token")
    challenge = query.get("hub.challenge")
    if query.get("hub.mode") != "subscribe" or not token or not challenge:
        return None
    if not hmac.compare_digest(token.encode("utf-8"), verify_token.encode("utf-8")):
        return None
    return challenge[:MAX_CHALLENGE_CHARS]
