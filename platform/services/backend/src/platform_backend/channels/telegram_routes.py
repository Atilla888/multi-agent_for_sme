"""Telegram webhook endpoint. Authenticity by the secret token given to setWebhook."""

import json
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response
from fastapi.responses import JSONResponse

from platform_backend.channels.routes import MAX_BODY_BYTES, _process
from platform_backend.channels.telegram import parse_update, verify_secret
from platform_backend.channels.wiring import TelegramServices, configured_telegram_services

router = APIRouter(prefix="/webhooks/telegram", tags=["channels"])


def telegram_services(request: Request) -> TelegramServices | None:
    configured = getattr(request.app.state, "telegram_services", None)
    if configured is not None:
        return configured  # type: ignore[no-any-return]
    try:
        return configured_telegram_services()
    except ValueError:
        return None


@router.post("")
async def receive(
    request: Request,
    background: BackgroundTasks,
    secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
) -> Response:
    services = telegram_services(request)
    if services is None:
        return JSONResponse(status_code=503, content={"code": "NOT_CONFIGURED"})
    if not verify_secret(services.settings.webhook_secret, secret):
        return JSONResponse(status_code=403, content={"code": "INVALID_SECRET"})
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"code": "PAYLOAD_TOO_LARGE"})
    try:
        payload = json.loads(body)
    except ValueError:
        return JSONResponse(status_code=400, content={"code": "INVALID_PAYLOAD"})
    message = parse_update(payload)
    # Telegram retries anything but 2xx, so ignored updates are still acknowledged.
    if message is not None:
        background.add_task(_process, services.inbox, services.settings.bot_id, message)
    return JSONResponse(status_code=200, content={"accepted": 1 if message else 0})
