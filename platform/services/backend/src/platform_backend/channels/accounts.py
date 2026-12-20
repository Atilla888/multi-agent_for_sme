"""Channel accounts an owner connects from the app: Telegram bot, WhatsApp number, Instagram.

Each business keeps its own keys (encrypted, see channels.secrets) in its integrations row and
gets its own webhook address, /webhooks/<channel>/<business id>, so an inbound request names
the business it belongs to and no lookup crosses tenants. Telegram works without a public
address: then the backend reads the bot's messages itself (getUpdates, see TelegramPoller).
"""

from __future__ import annotations

import logging
import os
import secrets as random_secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid5

import httpx
import psycopg

from platform_backend.channels import instagram_accounts as instagram
from platform_backend.channels.inbox import ChannelInbox
from platform_backend.channels.routing import live_routing
from platform_backend.channels.secrets import SecretsUnavailable, is_sealed, open_sealed, seal
from platform_backend.channels.telegram import TelegramClient, TelegramSettings, parse_update
from platform_backend.channels.whatsapp import WhatsAppClient, WhatsAppSettings
from platform_backend.repositories.postgres import PostgresDatabase

log = logging.getLogger("platform_backend.channels.accounts")
NAMESPACE = UUID("6f1c2d55-1f0e-4d8e-9a57-3c1f5d0b7a21")  # same as infra/telegram/setup_telegram.py
CHANNELS = ("TELEGRAM", "WHATSAPP", "INSTAGRAM")
TELEGRAM_API = "https://api.telegram.org"
META_GRAPH = "https://graph.facebook.com"
WHATSAPP_GRAPH_VERSION = "v26.0"


class ConnectFailure(Exception):
    """INVALID_TOKEN, ALREADY_CONNECTED_ELSEWHERE or CHANNEL_UNREACHABLE, shown to the owner."""

    def __init__(self, code: str, status: int) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def public_base_url() -> str | None:
    """The platform's public https address (a tunnel in local dev); None when there is none."""
    value = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return value if value.startswith("https://") else None


def webhook_url(channel: str, business_id: UUID) -> str | None:
    base = public_base_url()
    return f"{base}/webhooks/{channel.lower()}/{business_id}" if base else None


@dataclass(frozen=True)
class ChannelAccount:
    business_id: UUID
    integration_id: UUID
    channel: str
    provider_account_id: str
    keys: dict[str, Any]
    updated_at: Any = None

    @property
    def label(self) -> str | None:
        value = self.keys.get("label")
        return str(value) if value else None


def account_from_row(business_id: UUID, row: dict[str, Any]) -> ChannelAccount | None:
    """Only accounts connected from the app carry their keys; older env-based rows return None."""
    if not is_sealed(row.get("secret_reference")):
        return None
    try:
        keys = open_sealed(row["secret_reference"])
    except SecretsUnavailable:
        log.warning("channel keys for integration %s cannot be opened", row.get("id"))
        return None
    return ChannelAccount(
        business_id,
        row["id"],
        row["channel"],
        str(row["provider_account_id"]),
        keys,
        row.get("updated_at"),
    )


def load_account(
    database: PostgresDatabase, business_id: UUID, channel: str
) -> ChannelAccount | None:
    with database.transaction(business_id) as repository:
        row = repository.enabled_integration(channel)
    return account_from_row(business_id, row) if row else None


def sender_for(account: ChannelAccount, client: httpx.Client | None = None) -> Any:
    keys = account.keys
    if account.channel == "TELEGRAM":
        settings = TelegramSettings.model_construct(
            bot_token=keys["bot_token"],
            webhook_secret=keys.get("webhook_secret", ""),
            business_id=account.business_id,
            api_base_url=TELEGRAM_API,
        )
        return TelegramClient(settings, client)
    if account.channel == "WHATSAPP":
        settings = WhatsAppSettings.model_construct(
            verify_token=keys.get("verify_token", ""),
            app_secret=keys.get("app_secret", ""),
            access_token=keys["access_token"],
            phone_number_id=account.provider_account_id,
            business_id=account.business_id,
            graph_version=WHATSAPP_GRAPH_VERSION,
            graph_base_url=META_GRAPH,
            test_recipient_map="",
        )
        return WhatsAppClient(settings, client)
    if account.channel == "INSTAGRAM":
        return instagram.InstagramClient(account.provider_account_id, keys["access_token"], client)
    raise ValueError(f"Unknown channel {account.channel}")


# --- Connecting -----------------------------------------------------------------------


def _get_json(client: httpx.Client, method: str, url: str, **kwargs: Any) -> tuple[int, Any]:
    try:
        response = client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise ConnectFailure("CHANNEL_UNREACHABLE", 502) from exc
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, None


def _telegram(
    client: httpx.Client, token: str, method: str, body: dict[str, Any] | None = None
) -> Any:
    status, data = _get_json(client, "POST", f"{TELEGRAM_API}/bot{token}/{method}", json=body or {})
    if status in (401, 404) or (isinstance(data, dict) and data.get("error_code") in (401, 404)):
        raise ConnectFailure("INVALID_TOKEN", 400)
    if not isinstance(data, dict) or not data.get("ok"):
        raise ConnectFailure("CHANNEL_UNREACHABLE", 502)
    return data.get("result")


def _meta_rejected(status: int, data: Any) -> bool:
    error = data.get("error") if isinstance(data, dict) else None
    return status in (400, 401, 403, 404) or isinstance(error, dict)


def check_telegram(client: httpx.Client, keys: dict[str, str]) -> tuple[str, dict[str, Any]]:
    token = keys["bot_token"]
    if ":" not in token:
        raise ConnectFailure("INVALID_TOKEN", 400)
    me = _telegram(client, token, "getMe")
    bot_id = str(me.get("id")) if isinstance(me, dict) else ""
    if not bot_id:
        raise ConnectFailure("CHANNEL_UNREACHABLE", 502)
    username = me.get("username")
    return bot_id, {
        "bot_token": token,
        "webhook_secret": random_secrets.token_urlsafe(32),
        "label": f"@{username}" if username else me.get("first_name"),
    }


def check_whatsapp(client: httpx.Client, keys: dict[str, str]) -> tuple[str, dict[str, Any]]:
    number_id = keys["phone_number_id"]
    if not number_id.isdigit():
        raise ConnectFailure("INVALID_TOKEN", 400)
    status, data = _get_json(
        client,
        "GET",
        f"{META_GRAPH}/{WHATSAPP_GRAPH_VERSION}/{number_id}",
        params={"fields": "display_phone_number,verified_name"},
        headers={"Authorization": f"Bearer {keys['access_token']}"},
    )
    if _meta_rejected(status, data) or not isinstance(data, dict):
        raise ConnectFailure(
            "INVALID_TOKEN" if status < 500 else "CHANNEL_UNREACHABLE", 400 if status < 500 else 502
        )
    return number_id, {
        "access_token": keys["access_token"],
        "app_secret": keys["app_secret"],
        "verify_token": random_secrets.token_urlsafe(24),
        "label": data.get("display_phone_number") or data.get("verified_name"),
    }


def check_instagram(client: httpx.Client, keys: dict[str, str]) -> tuple[str, dict[str, Any]]:
    status, data = _get_json(
        client,
        "GET",
        f"{instagram.GRAPH_BASE_URL}/{instagram.GRAPH_VERSION}/me",
        params={"fields": "user_id,username", "access_token": keys["access_token"]},
    )
    if _meta_rejected(status, data) or not isinstance(data, dict):
        raise ConnectFailure(
            "INVALID_TOKEN" if status < 500 else "CHANNEL_UNREACHABLE", 400 if status < 500 else 502
        )
    profile = data.get("data")[0] if isinstance(data.get("data"), list) and data["data"] else data
    account_id = str(profile.get("user_id") or "")
    if not account_id:
        raise ConnectFailure("INVALID_TOKEN", 400)
    username = profile.get("username")
    return account_id, {
        "access_token": keys["access_token"],
        "app_secret": keys["app_secret"],
        "verify_token": random_secrets.token_urlsafe(24),
        "label": f"@{username}" if username else None,
    }


CHECKS = {"TELEGRAM": check_telegram, "WHATSAPP": check_whatsapp, "INSTAGRAM": check_instagram}


def connect(
    database: PostgresDatabase,
    business_id: UUID,
    channel: str,
    keys: dict[str, str],
    client: httpx.Client | None = None,
) -> ChannelAccount:
    """Check the keys with the provider, store them encrypted and start receiving messages."""
    http = client or httpx.Client(timeout=15)
    account_id, stored = CHECKS[channel](http, keys)
    try:
        reference = seal(stored)
    except SecretsUnavailable as exc:
        raise ConnectFailure("CHANNEL_UNREACHABLE", 503) from exc
    integration_id = uuid5(NAMESPACE, f"{business_id}:integration:{channel}:{account_id}")
    try:
        with database.transaction(business_id) as repository:
            saved = repository.save_integration(integration_id, channel, account_id, reference)
            if isinstance(saved, UUID):
                integration_id = saved
    except psycopg.errors.UniqueViolation as exc:
        # integrations has UNIQUE(channel, provider_account_id) across all businesses.
        raise ConnectFailure("ALREADY_CONNECTED_ELSEWHERE", 409) from exc
    account = ChannelAccount(business_id, integration_id, channel, account_id, stored)
    if channel == "INSTAGRAM":
        _subscribe_instagram(http, account)
    if channel == "TELEGRAM":
        _start_telegram_delivery(http, account)
    return account


def _subscribe_instagram(client: httpx.Client, account: ChannelAccount) -> None:
    """Ask Meta to send this account's messages to the app's webhook (best effort: Meta only
    accepts it once the owner has saved the callback address in the dashboard)."""
    try:
        client.post(
            f"{instagram.GRAPH_BASE_URL}/{instagram.GRAPH_VERSION}/{account.provider_account_id}/subscribed_apps",
            params={"subscribed_fields": "messages", "access_token": account.keys["access_token"]},
        )
    except httpx.HTTPError:
        log.info("instagram subscribed_apps not reachable yet")


def _start_telegram_delivery(client: httpx.Client, account: ChannelAccount) -> None:
    """Telegram is always read by polling: it needs no public address, so a laptop or a
    tunnel that went away never silences the bot. getUpdates refuses while a webhook is set."""
    _telegram(client, account.keys["bot_token"], "deleteWebhook", {"drop_pending_updates": False})
    poller = TelegramPoller.running()
    if poller is not None:
        poller.wake()


def disconnect(database: PostgresDatabase, business_id: UUID, channel: str) -> bool:
    with database.transaction(business_id) as repository:
        rows = repository.disable_integrations(channel)
    if channel == "TELEGRAM":
        for row in rows:
            account = account_from_row(business_id, {**row, "channel": channel})
            if account is not None:
                try:
                    _telegram(httpx.Client(timeout=10), account.keys["bot_token"], "deleteWebhook")
                except ConnectFailure:
                    pass
    return bool(rows)


def describe(business_id: UUID, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The three channel cards for the owner: connected account, last message, Meta setup."""
    items = []
    for channel in CHANNELS:
        row = next((r for r in rows if r["channel"] == channel and r["enabled"]), None)
        account = account_from_row(business_id, row) if row else None
        setup = None
        if account is not None and channel in ("WHATSAPP", "INSTAGRAM"):
            setup = {
                "callback_url": webhook_url(channel, business_id),
                "verify_token": account.keys.get("verify_token"),
            }
        items.append(
            {
                "channel": channel,
                "connected": row is not None,
                "account": (account.label if account else None)
                or (row["provider_account_id"] if row else None),
                "connected_at": row["updated_at"] if row else None,
                "last_message_at": row.get("last_message_at") if row else None,
                "setup": setup,
            }
        )
    return items


# --- Inbound -----------------------------------------------------------------------------


class ChannelRegistry:
    """Inboxes for app-connected accounts, rebuilt when the owner reconnects."""

    def __init__(self, database: PostgresDatabase, specialists_factory: Any) -> None:
        self._database = database
        self._factory = specialists_factory
        self._specialists: Any = None
        self._inboxes: dict[tuple[UUID, Any], ChannelInbox] = {}
        self._lock = threading.Lock()

    def inbox_for(self, account: ChannelAccount) -> ChannelInbox:
        key = (
            account.integration_id,
            account.updated_at,
            account.keys.get("access_token") or account.keys.get("bot_token"),
        )
        with self._lock:
            if self._specialists is None:
                self._specialists = self._factory(self._database)
            inbox = self._inboxes.get(key)
            if inbox is None:
                inbox = ChannelInbox(
                    self._database,
                    self._specialists,
                    sender_for(account),
                    business_id=account.business_id,
                    channel=account.channel,
                    run_timeout_seconds=int(os.environ.get("CHANNEL_RUN_TIMEOUT_SECONDS", "60")),
                    **live_routing(),
                )
                self._inboxes[key] = inbox
            return inbox


class TelegramPoller(threading.Thread):
    """Reads messages of bots connected without a public address (Telegram getUpdates)."""

    _instance: TelegramPoller | None = None

    def __init__(
        self, database: PostgresDatabase, registry: ChannelRegistry, runtime_url: str
    ) -> None:
        super().__init__(name="telegram-poller", daemon=True)
        self._database = database
        self._registry = registry
        self._runtime_url = runtime_url
        self._offsets: dict[UUID, int] = {}
        self._wake = threading.Event()
        self._client = httpx.Client(timeout=15)
        # Agent runs take seconds; they run beside the loop so other bots keep being read.
        self._workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="telegram-reply")

    @classmethod
    def running(cls) -> TelegramPoller | None:
        return cls._instance

    @classmethod
    def start_once(
        cls, database: PostgresDatabase, registry: ChannelRegistry, runtime_url: str
    ) -> None:
        if cls._instance is not None:
            return
        cls._instance = cls(database, registry, runtime_url)
        cls._instance.start()
        log.warning("Telegram bots connected in the app are read by polling")

    def wake(self) -> None:
        self._wake.set()

    def _accounts(self) -> list[ChannelAccount]:
        with psycopg.connect(self._runtime_url, autocommit=True) as connection:
            rows = connection.execute(
                "SELECT business_id, integration_id, secret_reference "
                "FROM polled_telegram_integrations()"
            ).fetchall()
        accounts = []
        for business_id, integration_id, reference in rows:
            account = account_from_row(
                business_id,
                {
                    "id": integration_id,
                    "channel": "TELEGRAM",
                    "provider_account_id": "",
                    "secret_reference": reference,
                },
            )
            if account is not None:
                accounts.append(account)
        return accounts

    def run(self) -> None:
        while True:
            try:
                accounts = self._accounts()
            except psycopg.Error:
                log.warning("telegram poller cannot read integrations")
                accounts = []
            for account in accounts:
                self._poll(account)
            self._wake.wait(2.0)
            self._wake.clear()

    def _poll(self, account: ChannelAccount) -> None:
        token = account.keys["bot_token"]
        offset = self._offsets.get(account.integration_id)
        body: dict[str, Any] = {"timeout": 0, "allowed_updates": ["message"]}
        if offset is not None:
            body["offset"] = offset
        try:
            response = self._client.post(f"{TELEGRAM_API}/bot{token}/getUpdates", json=body)
            data = response.json()
        except (httpx.HTTPError, ValueError):
            log.warning("telegram getUpdates failed for integration %s", account.integration_id)
            return
        if isinstance(data, dict) and data.get("error_code") == 409:
            # A webhook is still set (e.g. from an older setup): remove it and read next round.
            try:
                self._client.post(f"{TELEGRAM_API}/bot{token}/deleteWebhook", json={})
            except httpx.HTTPError:
                pass
            return
        if not isinstance(data, dict) or not data.get("ok"):
            return
        bot_id = token.split(":", 1)[0]
        for update in data.get("result") or []:
            update_id = update.get("update_id") if isinstance(update, dict) else None
            if isinstance(update_id, int):
                self._offsets[account.integration_id] = update_id + 1
            raw = update.get("message") if isinstance(update, dict) else None
            log.info(
                "telegram update %s: message %s, date %s, edit %s, keys %s",
                update_id,
                raw.get("message_id") if isinstance(raw, dict) else None,
                raw.get("date") if isinstance(raw, dict) else None,
                raw.get("edit_date") if isinstance(raw, dict) else None,
                sorted(update) if isinstance(update, dict) else None,
            )
            message = parse_update(update)
            if message is None:
                continue
            self._workers.submit(self._handle, account, bot_id, message)

    def _handle(self, account: ChannelAccount, bot_id: str, message: Any) -> None:
        try:
            self._registry.inbox_for(account).handle(bot_id, message)
        except Exception:  # noqa: BLE001 - one bad message must not stop the poller
            log.exception("telegram polled message failed")
