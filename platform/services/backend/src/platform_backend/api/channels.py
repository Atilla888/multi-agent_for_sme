"""Owner-connected channels: list, connect, disconnect, and each business's webhooks.

GET    /channels                         every channel card (staff may read)
POST   /channels/{telegram|whatsapp|instagram}   check keys with the provider, store, start
DELETE /channels/{channel}               stop answering there
GET/POST /webhooks/{whatsapp|instagram}/{business_id}   Meta verification and messages
POST   /webhooks/telegram/{business_id}  Telegram updates (when a public address exists)
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from platform_backend.api.reads import Principal, Services
from platform_backend.channels import accounts
from platform_backend.channels import instagram_accounts as instagram
from platform_backend.channels.routes import MAX_BODY_BYTES
from platform_backend.channels.telegram import parse_update, verify_secret
from platform_backend.channels.whatsapp import parse_webhook, verify_signature
from platform_backend.infrastructure.settings import Settings
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.security.policy import require_owner

router = APIRouter()
log = logging.getLogger("platform_backend.api.channels")
PATH_CHANNELS = {"telegram": "TELEGRAM", "whatsapp": "WHATSAPP", "instagram": "INSTAGRAM"}

Key = Annotated[str, Field(min_length=1, max_length=4096)]


class TelegramKeys(BaseModel):
    bot_token: Key


class WhatsAppKeys(BaseModel):
    phone_number_id: Key
    access_token: Key
    app_secret: Key


class InstagramKeys(BaseModel):
    access_token: Key
    app_secret: Key


def _code(code: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code})


def _cards(scope: Any, http: Any) -> dict[str, Any]:
    with http.database.transaction(scope.business_id) as repository:
        rows = repository.channel_integrations()
    return {
        "public_url_ready": accounts.public_base_url() is not None,
        "items": accounts.describe(scope.business_id, rows),
    }


def _card(scope: Any, http: Any, channel: str) -> dict[str, Any]:
    return next(item for item in _cards(scope, http)["items"] if item["channel"] == channel)


@router.get("/channels")
def list_channels(scope: Principal, http: Services) -> dict[str, Any]:
    return _cards(scope, http)


def _connect(scope: Any, http: Any, channel: str, keys: dict[str, str]) -> Any:
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
    cleaned = {name: value.strip() for name, value in keys.items()}
    if not all(cleaned.values()):
        return _code("VALIDATION_ERROR", 422)
    try:
        accounts.connect(http.database, scope.business_id, channel, cleaned)
    except accounts.ConnectFailure as failure:
        return _code(failure.code, failure.status)
    return _card(scope, http, channel)


@router.post("/channels/telegram")
def connect_telegram(body: TelegramKeys, scope: Principal, http: Services) -> Any:
    return _connect(scope, http, "TELEGRAM", body.model_dump())


@router.post("/channels/whatsapp")
def connect_whatsapp(body: WhatsAppKeys, scope: Principal, http: Services) -> Any:
    return _connect(scope, http, "WHATSAPP", body.model_dump())


@router.post("/channels/instagram")
def connect_instagram(body: InstagramKeys, scope: Principal, http: Services) -> Any:
    return _connect(scope, http, "INSTAGRAM", body.model_dump())


@router.delete("/channels/{channel}")
def disconnect_channel(channel: str, scope: Principal, http: Services) -> Any:
    if channel not in PATH_CHANNELS:
        return _code("NOT_FOUND", 404)
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
    accounts.disconnect(http.database, scope.business_id, PATH_CHANNELS[channel])
    return {"disconnected": True}


# --- Webhooks, one address per business ------------------------------------------------


@lru_cache(maxsize=1)
def _database() -> PostgresDatabase:
    return PostgresDatabase(Settings.model_validate({}).database_url)


def webhook_database(request: Request) -> PostgresDatabase:
    configured = getattr(request.app.state, "http_services", None)
    return configured.database if configured is not None else _database()


@lru_cache(maxsize=1)
def _registry() -> accounts.ChannelRegistry:
    from platform_backend.channels.wiring import _specialists  # heavy imports, built on first use

    return accounts.ChannelRegistry(_database(), _specialists)


def channel_registry(request: Request) -> accounts.ChannelRegistry:
    configured = getattr(request.app.state, "channel_registry", None)
    return configured if configured is not None else _registry()


def _account(request: Request, business_id: UUID, channel: str) -> accounts.ChannelAccount | None:
    return accounts.load_account(webhook_database(request), business_id, channel)


def _handle(
    registry: accounts.ChannelRegistry,
    account: accounts.ChannelAccount,
    provider_id: str,
    message: Any,
) -> None:
    try:
        registry.inbox_for(account).handle(provider_id, message)
    except Exception:  # noqa: BLE001 - a background task must never crash the worker
        log.exception("channel inbound processing failed")


def _meta_verify(
    request: Request,
    business_id: UUID,
    channel: str,
    mode: str | None,
    token: str | None,
    challenge: str | None,
) -> Response:
    account = _account(request, business_id, channel)
    if account is None:
        return _code("NOT_CONFIGURED", 404)
    if mode == "subscribe" and token and token == account.keys.get("verify_token") and challenge:
        return PlainTextResponse(challenge[:256])
    return _code("VERIFICATION_FAILED", 403)


async def _meta_body(
    request: Request, account: accounts.ChannelAccount, signature: str | None
) -> Any:
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return _code("PAYLOAD_TOO_LARGE", 413)
    if not verify_signature(str(account.keys.get("app_secret", "")), body, signature):
        return _code("INVALID_SIGNATURE", 403)
    try:
        return json.loads(body)
    except ValueError:
        return _code("INVALID_PAYLOAD", 400)


Mode = Annotated[str | None, Query(alias="hub.mode")]
VerifyToken = Annotated[str | None, Query(alias="hub.verify_token")]
Challenge = Annotated[str | None, Query(alias="hub.challenge")]
Signature = Annotated[str | None, Header(alias="X-Hub-Signature-256")]


@router.get("/webhooks/whatsapp/{business_id}")
def whatsapp_verify(
    request: Request,
    business_id: UUID,
    mode: Mode = None,
    token: VerifyToken = None,
    challenge: Challenge = None,
) -> Response:
    return _meta_verify(request, business_id, "WHATSAPP", mode, token, challenge)


@router.post("/webhooks/whatsapp/{business_id}")
async def whatsapp_receive(
    request: Request, business_id: UUID, background: BackgroundTasks, signature: Signature = None
) -> Response:
    account = _account(request, business_id, "WHATSAPP")
    if account is None:
        return _code("NOT_CONFIGURED", 404)
    payload = await _meta_body(request, account, signature)
    if isinstance(payload, Response):
        return payload
    events = parse_webhook(payload)
    registry = channel_registry(request)
    accepted = 0
    for number_id, message in events.messages:
        if number_id == account.provider_account_id:
            background.add_task(_handle, registry, account, number_id, message)
            accepted += 1
    for number_id, status in events.statuses:
        if number_id == account.provider_account_id:
            background.add_task(registry.inbox_for(account).record_status, number_id, status)
    return JSONResponse(status_code=200, content={"accepted": accepted})


@router.get("/webhooks/instagram/{business_id}")
def instagram_verify(
    request: Request,
    business_id: UUID,
    mode: Mode = None,
    token: VerifyToken = None,
    challenge: Challenge = None,
) -> Response:
    return _meta_verify(request, business_id, "INSTAGRAM", mode, token, challenge)


@router.post("/webhooks/instagram/{business_id}")
async def instagram_receive(
    request: Request, business_id: UUID, background: BackgroundTasks, signature: Signature = None
) -> Response:
    account = _account(request, business_id, "INSTAGRAM")
    if account is None:
        return _code("NOT_CONFIGURED", 404)
    payload = await _meta_body(request, account, signature)
    if isinstance(payload, Response):
        return payload
    registry = channel_registry(request)
    accepted = 0
    for account_id, message in instagram.parse_webhook(payload):
        if account_id == account.provider_account_id:
            background.add_task(_handle, registry, account, account_id, message)
            accepted += 1
    return JSONResponse(status_code=200, content={"accepted": accepted})


@router.post("/webhooks/telegram/{business_id}")
async def telegram_receive(
    request: Request,
    business_id: UUID,
    background: BackgroundTasks,
    secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
) -> Response:
    account = _account(request, business_id, "TELEGRAM")
    if account is None:
        return _code("NOT_CONFIGURED", 404)
    if not verify_secret(str(account.keys.get("webhook_secret", "")), secret):
        return _code("INVALID_SECRET", 403)
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return _code("PAYLOAD_TOO_LARGE", 413)
    try:
        message = parse_update(json.loads(body))
    except ValueError:
        return _code("INVALID_PAYLOAD", 400)
    if message is not None:
        background.add_task(
            _handle, channel_registry(request), account, account.provider_account_id, message
        )
    return JSONResponse(status_code=200, content={"accepted": 1 if message else 0})
