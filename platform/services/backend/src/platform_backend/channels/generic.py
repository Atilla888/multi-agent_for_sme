"""Config-driven webhook adapter: add a messenger with a JSON description, no code.

Each entry of the ``CHANNEL_WEBHOOKS`` config describes one messenger: how its calls are
authenticated, where the message fields sit in its JSON, and how to send a reply. Secrets
are never written into the config: it names environment variables (``secret_env``,
``${env:NAME}``) that hold them. Example and field reference: docs/ADDING_A_MESSENGER.md.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import re
from collections.abc import Mapping
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from platform_backend.channels.base import (
    NO_EVENTS,
    ChannelAdapter,
    ChannelSendError,
    DeliveryStatus,
    InboundMessage,
    WebhookEvents,
    clip_name,
    clip_text,
)
from platform_backend.channels.meta import verify_handshake

log = logging.getLogger("platform_backend.channels.generic")

BUILTIN_SLUGS = frozenset({"whatsapp", "telegram", "instagram"})
RESERVED_CHANNELS = frozenset({"WHATSAPP", "TELEGRAM", "INSTAGRAM", "WEB"})
ENV_REFERENCE = re.compile(r"\$\{env:([A-Z][A-Z0-9_]*)\}")
PLACEHOLDER = re.compile(r"\{(to|text|reply_to)\}")
STATUSES = frozenset({"PENDING_DELIVERY", "DELIVERED", "FAILED"})
MAX_OUTBOUND_CHARS = 4096


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HmacAuth(_Strict):
    """HMAC of the raw body under a secret, carried in a header."""

    type: Literal["hmac-sha256", "hmac-sha1"]
    header: str
    secret_env: str
    prefix: str = ""
    """Text before the digest in the header, e.g. ``sha256=``."""
    encoding: Literal["hex", "base64"] = "hex"


class SharedSecretAuth(_Strict):
    """A static secret the messenger echoes in a header on every call."""

    type: Literal["shared-secret"]
    header: str
    secret_env: str


class Handshake(_Strict):
    """GET verification. Only Meta's ``hub.challenge`` scheme is supported."""

    type: Literal["meta-hub"]
    verify_token_env: str


class FieldMap(_Strict):
    """Dotted paths into one event; digits index lists (``messages.0.text``)."""

    message_id: str
    user_id: str
    text: str | None = None
    display_name: str | None = None
    type: str | None = None


class Inbound(_Strict):
    events: str = ""
    """Path to the list of events; empty means the payload itself is one event."""
    match: dict[str, Any] = Field(default_factory=dict)
    """Path -> required value; events that differ are skipped."""
    skip_when: list[str] = Field(default_factory=list)
    """Paths whose truthy value marks an event to skip (echoes, bots, groups)."""
    fields: FieldMap
    text_types: list[str] = Field(default_factory=lambda: ["text"])
    """Values of ``fields.type`` that carry text; others become non-text messages."""


class StatusFields(_Strict):
    message_id: str
    status: str


class Statuses(_Strict):
    events: str = ""
    match: dict[str, Any] = Field(default_factory=dict)
    fields: StatusFields
    map: dict[str, str]
    """Messenger status value -> PENDING_DELIVERY, DELIVERED or FAILED."""

    @field_validator("map")
    @classmethod
    def _known_statuses(cls, value: dict[str, str]) -> dict[str, str]:
        unknown = set(value.values()) - STATUSES
        if unknown:
            raise ValueError(f"unknown inbox statuses: {sorted(unknown)}")
        return value


class Outbound(_Strict):
    url: str
    method: Literal["POST", "PUT"] = "POST"
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any]
    """JSON template; ``{to}``, ``{text}`` and ``{reply_to}`` are filled in string values."""
    message_id_path: str | None = None
    """Where the provider message id sits in the response; None means none is returned."""
    success: dict[str, Any] = Field(default_factory=dict)
    """Path -> value the response must carry, for APIs that answer errors with HTTP 200."""
    confirms_delivery: bool = False
    max_chars: int = Field(default=MAX_OUTBOUND_CHARS, ge=1, le=65_536)


class GenericChannelConfig(_Strict):
    slug: Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,31}$")]
    channel: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{1,31}$")]
    """Stored on integrations and customer identities; also shown in the inbox."""
    business_id: UUID
    account_id: str = Field(min_length=1, max_length=200)
    """The integration row's provider account id for this messenger."""
    auth: HmacAuth | SharedSecretAuth = Field(discriminator="type")
    handshake: Handshake | None = None
    inbound: Inbound
    statuses: Statuses | None = None
    outbound: Outbound

    @field_validator("slug")
    @classmethod
    def _not_builtin_slug(cls, value: str) -> str:
        if value in BUILTIN_SLUGS:
            raise ValueError(f"'{value}' has a built-in adapter")
        return value

    @field_validator("channel")
    @classmethod
    def _not_builtin_channel(cls, value: str) -> str:
        if value in RESERVED_CHANNELS:
            raise ValueError(f"'{value}' is reserved for a built-in channel")
        return value


# --- payload paths --------------------------------------------------------------------

_MISSING = object()


def lookup(data: Any, path: str | None) -> Any:
    """Value at a dotted path, or a sentinel when any step is missing."""
    if path is None:
        return _MISSING
    if path == "":
        return data
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return _MISSING
    return current


def _scalar(value: Any) -> str | None:
    """Ids may arrive as numbers; anything else (objects, bools, missing) is rejected."""
    if isinstance(value, bool) or value is _MISSING or value is None:
        return None
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value:
        return value[:200]
    return None


def _events(payload: Any, path: str) -> list[Any]:
    found = lookup(payload, path)
    if path == "":
        return [found]
    return found if isinstance(found, list) else []


def _truthy(value: Any) -> bool:
    return value is not _MISSING and bool(value)


def _matches(event: Any, match: Mapping[str, Any]) -> bool:
    return all(lookup(event, path) == expected for path, expected in match.items())


# --- secrets --------------------------------------------------------------------------


def _secret(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        # Names only: the error is safe to log, the value never is.
        raise ValueError(f"environment variable {name} is not set")
    return value


def _resolve_env(template: str) -> str:
    return ENV_REFERENCE.sub(lambda match: _secret(match.group(1)), template)


def _env_names(config: GenericChannelConfig) -> set[str]:
    names = {config.auth.secret_env}
    if config.handshake is not None:
        names.add(config.handshake.verify_token_env)
    for template in [config.outbound.url, *config.outbound.headers.values()]:
        names.update(ENV_REFERENCE.findall(template))
    return names


# --- outbound -------------------------------------------------------------------------


def _fill(template: Any, values: Mapping[str, str]) -> Any:
    """Single-pass placeholder fill, so customer text can never inject a placeholder."""
    if isinstance(template, str):
        return PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
    if isinstance(template, list):
        return [_fill(item, values) for item in template]
    if isinstance(template, dict):
        return {key: _fill(item, values) for key, item in template.items()}
    return template


class GenericWebhookClient:
    def __init__(self, config: GenericChannelConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._client = client or httpx.Client(timeout=15)

    @property
    def confirms_delivery(self) -> bool:
        return self._config.outbound.confirms_delivery

    def send_text(self, to: str, text: str, *, reply_to_message_id: str | None = None) -> str:
        outbound = self._config.outbound
        body = _fill(
            outbound.body,
            {"to": to, "text": text[: outbound.max_chars], "reply_to": reply_to_message_id or ""},
        )
        try:
            url = _resolve_env(outbound.url)
            headers = {key: _resolve_env(value) for key, value in outbound.headers.items()}
        except ValueError as exc:
            log.warning("%s outbound is misconfigured: %s", self._config.channel, exc)
            raise ChannelSendError(f"{self._config.channel} is not configured") from exc
        try:
            response = self._client.request(outbound.method, url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            # The URL may carry a token, so neither it nor the exception text is logged.
            log.warning("%s transport error: %s", self._config.channel, type(exc).__name__)
            raise ChannelSendError(f"{self._config.channel} transport failed") from exc
        if response.status_code >= 400:
            log.warning("%s rejected message: HTTP %s", self._config.channel, response.status_code)
            raise ChannelSendError(
                f"{self._config.channel} rejected the message ({response.status_code})"
            )
        if outbound.message_id_path is None and not outbound.success:
            # No provider id: a local one keeps the outbound row unique and traceable.
            return f"{self._config.slug}:{uuid4().hex}"
        try:
            data = response.json()
        except ValueError as exc:
            raise ChannelSendError(
                f"{self._config.channel} returned an unexpected response"
            ) from exc
        if not _matches(data, outbound.success):
            log.warning("%s refused message in a 2xx response", self._config.channel)
            raise ChannelSendError(f"{self._config.channel} refused the message")
        if outbound.message_id_path is None:
            return f"{self._config.slug}:{uuid4().hex}"
        message_id = _scalar(lookup(data, outbound.message_id_path))
        if message_id is None:
            raise ChannelSendError(f"{self._config.channel} returned no message id")
        return message_id


# --- adapter --------------------------------------------------------------------------


class GenericWebhookAdapter(ChannelAdapter):
    def __init__(self, config: GenericChannelConfig) -> None:
        self.config = config
        self.channel = config.channel
        self.slug = config.slug
        self.supports_handshake = config.handshake is not None
        self.auth_failure_code = (
            "INVALID_SECRET" if config.auth.type == "shared-secret" else "INVALID_SIGNATURE"
        )

    @property
    def business_id(self) -> UUID:
        return self.config.business_id

    def check_environment(self) -> None:
        """Fail fast (ValueError naming the variable) when a referenced secret is unset."""
        for name in sorted(_env_names(self.config)):
            _secret(name)

    def handshake(self, query: Mapping[str, str]) -> str | None:
        if self.config.handshake is None:
            return None
        return verify_handshake(_secret(self.config.handshake.verify_token_env), query)

    def authenticate(self, headers: Mapping[str, str], body: bytes) -> bool:
        auth = self.config.auth
        provided = headers.get(auth.header)
        if not provided:
            return False
        secret = _secret(auth.secret_env).encode("utf-8")
        if isinstance(auth, SharedSecretAuth):
            return hmac.compare_digest(secret, provided.encode("utf-8"))
        if not provided.startswith(auth.prefix):
            return False
        algorithm = hashlib.sha256 if auth.type == "hmac-sha256" else hashlib.sha1
        digest = hmac.new(secret, body, algorithm).digest()
        expected = digest.hex() if auth.encoding == "hex" else base64.b64encode(digest).decode()
        return hmac.compare_digest(
            expected.encode("ascii"), provided[len(auth.prefix) :].encode("utf-8")
        )

    def parse(self, payload: Any) -> WebhookEvents:
        if not isinstance(payload, dict | list):
            return NO_EVENTS
        account = self.config.account_id
        inbound = self.config.inbound
        messages: list[tuple[str, InboundMessage]] = []
        for event in _events(payload, inbound.events):
            if not _matches(event, inbound.match):
                continue
            if any(_truthy(lookup(event, path)) for path in inbound.skip_when):
                continue
            message = self._message(event)
            if message is not None:
                messages.append((account, message))
        statuses: list[tuple[str, DeliveryStatus]] = []
        if self.config.statuses is not None:
            spec = self.config.statuses
            for event in _events(payload, spec.events):
                if not _matches(event, spec.match):
                    continue
                message_id = _scalar(lookup(event, spec.fields.message_id))
                mapped = spec.map.get(str(lookup(event, spec.fields.status)))
                if message_id and mapped:
                    statuses.append((account, DeliveryStatus(message_id, mapped)))
        return WebhookEvents(tuple(messages), tuple(statuses))

    def _message(self, event: Any) -> InboundMessage | None:
        fields = self.config.inbound.fields
        message_id = _scalar(lookup(event, fields.message_id))
        user_id = _scalar(lookup(event, fields.user_id))
        if message_id is None or user_id is None:
            return None
        raw_type = lookup(event, fields.type)
        kind = str(raw_type)[:40] if isinstance(raw_type, str | int) else None
        raw_text = lookup(event, fields.text)
        text = clip_text(raw_text) if raw_text is not _MISSING else None
        if kind is None:
            kind = "text" if isinstance(raw_text, str) else "unknown"
        if kind not in self.config.inbound.text_types:
            text = None
        name = lookup(event, fields.display_name)
        return InboundMessage(
            message_id,
            user_id,
            clip_name(name) if name is not _MISSING else None,
            text,
            kind,
        )

    @cached_property
    def _sender(self) -> GenericWebhookClient:
        return GenericWebhookClient(self.config)

    def build_sender(self) -> GenericWebhookClient:
        return self._sender


# --- loading --------------------------------------------------------------------------


def load_configs(environ: Mapping[str, str] | None = None) -> dict[str, GenericChannelConfig]:
    """Generic channels by slug from ``CHANNEL_WEBHOOKS`` (inline JSON list) or
    ``CHANNEL_WEBHOOKS_FILE`` (path to one). Raises ValueError on an invalid config."""
    env = os.environ if environ is None else environ
    inline = env.get("CHANNEL_WEBHOOKS", "").strip()
    path = env.get("CHANNEL_WEBHOOKS_FILE", "").strip()
    if not inline and not path:
        return {}
    raw = inline or Path(path).read_text(encoding="utf-8")
    try:
        entries = json.loads(raw)
    except ValueError as exc:
        raise ValueError("CHANNEL_WEBHOOKS is not valid JSON") from exc
    if not isinstance(entries, list):
        raise ValueError("CHANNEL_WEBHOOKS must be a JSON list")
    configs: dict[str, GenericChannelConfig] = {}
    for entry in entries:
        config = GenericChannelConfig.model_validate(entry)
        if config.slug in configs:
            raise ValueError(f"duplicate channel slug '{config.slug}'")
        configs[config.slug] = config
    return configs
