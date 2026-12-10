"""Channel keys an owner pasted in the app, encrypted before they reach the database.

The database holds `enc:v1:<Fernet token>` in integrations.secret_reference; the key lives
only in the backend environment (CHANNEL_SECRETS_KEY). Rows written by the older setup
scripts keep their `env:...` reference and are read from the environment instead.
"""

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "enc:v1:"


class SecretsUnavailable(Exception):
    """No CHANNEL_SECRETS_KEY, or a stored value that this key cannot open."""


def _fernet() -> Fernet:
    raw = os.environ.get("CHANNEL_SECRETS_KEY", "").strip()
    if len(raw) < 32:
        raise SecretsUnavailable("CHANNEL_SECRETS_KEY is not configured")
    # Any long random string works: it is stretched into a Fernet key.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest()))


def seal(values: dict[str, Any]) -> str:
    token = _fernet().encrypt(json.dumps(values, separators=(",", ":")).encode("utf-8"))
    return PREFIX + token.decode("ascii")


def is_sealed(reference: str | None) -> bool:
    return bool(reference) and str(reference).startswith(PREFIX)


def open_sealed(reference: str) -> dict[str, Any]:
    if not is_sealed(reference):
        raise SecretsUnavailable("Not an encrypted channel reference")
    try:
        data = json.loads(_fernet().decrypt(reference[len(PREFIX) :].encode("ascii")))
    except (InvalidToken, ValueError) as exc:
        raise SecretsUnavailable("Stored channel keys cannot be opened") from exc
    if not isinstance(data, dict):
        raise SecretsUnavailable("Stored channel keys are malformed")
    return data
