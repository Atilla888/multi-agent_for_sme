"""The owner's assistant over HTTP: one question from any staff screen."""

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from platform_backend.api.configuration import HttpServices
from platform_backend.api.reads import Principal, Services, _channel_connected
from platform_backend.application.assistant_screens import MAX_PATH
from platform_backend.application.shop_assistant import MAX_QUESTION, ShopAssistant, shop_assistant

router = APIRouter()


class AssistantQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    # The address of the open screen with its filters, e.g. "/orders?status=NEEDS_ATTENTION".
    path: str = Field(default="/", max_length=MAX_PATH)
    locale: Literal["en", "ru", "kk"] = "ru"
    # From the previous answer, to go on with the same chat.
    thread_id: UUID | None = None


def _assistant(request: Request, http: HttpServices) -> ShopAssistant:
    """One assistant per app; tests put their own on app.state."""
    state = request.app.state
    if getattr(state, "shop_assistant", None) is None:
        state.shop_assistant = shop_assistant(http.database)
    return state.shop_assistant  # type: ignore[no-any-return]


@router.post("/assistant/ask")
def ask_assistant(
    payload: AssistantQuestion, request: Request, scope: Principal, http: Services
) -> dict[str, Any]:
    """Owner only. The server reads every figure itself; the address only says which screen."""
    return (
        _assistant(request, http)
        .ask(
            scope,
            payload.question,
            path=payload.path,
            locale=payload.locale,
            thread_id=payload.thread_id,
            channel_connected=lambda channel: _channel_connected(
                request, channel, scope.business_id
            ),
        )
        .as_dict()
    )
