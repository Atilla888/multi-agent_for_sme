"""Webhook endpoints for every messenger: ``/webhooks/<slug>``.

The adapter decides authenticity (signature or secret) and parsing; this module only
enforces the size limit, acknowledges fast and hands events to the inbox after the
response is sent. Paths for WhatsApp and Telegram are unchanged.
"""

import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Path, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from platform_backend.channels.base import MAX_BODY_BYTES, DeliveryStatus, InboundMessage
from platform_backend.channels.wiring import Endpoint, UnknownChannel, endpoint_for_slug

router = APIRouter(prefix="/webhooks", tags=["channels"])
log = logging.getLogger("platform_backend.channels")

__all__ = ["MAX_BODY_BYTES", "router"]

Slug = Annotated[str, Path(pattern=r"^[a-z][a-z0-9-]{1,31}$")]


def _endpoint(request: Request, slug: str) -> Endpoint | JSONResponse:
    try:
        return endpoint_for_slug(request.app.state, slug)
    except UnknownChannel:
        return JSONResponse(status_code=404, content={"code": "UNKNOWN_CHANNEL"})
    except (ValueError, OSError) as exc:
        # Settings errors name the missing variables, never their values.
        log.warning("channel %s is not configured: %s", slug, type(exc).__name__)
        return JSONResponse(status_code=503, content={"code": "NOT_CONFIGURED"})


@router.get("/{slug}")
def verify(request: Request, slug: Slug) -> Response:
    endpoint = _endpoint(request, slug)
    if isinstance(endpoint, JSONResponse):
        return endpoint
    adapter = endpoint.adapter
    if not adapter.supports_handshake:
        return JSONResponse(status_code=405, content={"detail": "Method Not Allowed"})
    try:
        challenge = adapter.handshake(request.query_params)
    except ValueError:
        return JSONResponse(status_code=503, content={"code": "NOT_CONFIGURED"})
    if challenge is None:
        return JSONResponse(status_code=403, content={"code": "VERIFICATION_FAILED"})
    return PlainTextResponse(challenge)


@router.post("/{slug}")
async def receive(request: Request, background: BackgroundTasks, slug: Slug) -> Response:
    endpoint = _endpoint(request, slug)
    if isinstance(endpoint, JSONResponse):
        return endpoint
    adapter = endpoint.adapter
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"code": "PAYLOAD_TOO_LARGE"})
    try:
        authentic = adapter.authenticate(request.headers, body)
    except ValueError:
        return JSONResponse(status_code=503, content={"code": "NOT_CONFIGURED"})
    if not authentic:
        return JSONResponse(status_code=403, content={"code": adapter.auth_failure_code})
    try:
        events = adapter.parse(json.loads(body))
    except ValueError:
        return JSONResponse(status_code=400, content={"code": "INVALID_PAYLOAD"})
    # Messengers expect a fast 200; the agent run happens after the response is sent.
    for account_id, message in events.messages:
        background.add_task(_process, endpoint.inbox, account_id, message)
    for account_id, status in events.statuses:
        background.add_task(_record, endpoint.inbox, account_id, status)
    return JSONResponse(status_code=200, content=adapter.acknowledgement(events))


def _process(inbox: Any, account_id: str, message: InboundMessage) -> None:
    try:
        reply = inbox.handle(account_id, message)
    except Exception:  # noqa: BLE001 - a background task must never crash the worker
        log.exception(
            "channel inbound processing failed", extra={"message": message.provider_message_id}
        )
        return
    if reply is not None:
        log.info(
            "channel reply",
            extra={
                "conversation": str(reply.conversation_id),
                "outcome": reply.outcome,
                "delivered": reply.delivered,
            },
        )


def _record(inbox: Any, account_id: str, status: DeliveryStatus) -> None:
    try:
        inbox.record_status(account_id, status)
    except Exception:  # noqa: BLE001
        log.exception("channel status processing failed")
