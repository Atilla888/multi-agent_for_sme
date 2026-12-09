"""Telegram adapter and webhook behaviour with fakes; no network, no database."""

import json
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from platform_backend.api.app import create_app
from platform_backend.channels.telegram import (
    TelegramClient,
    TelegramSettings,
    parse_update,
    split_message_key,
    verify_secret,
)
from platform_backend.channels.whatsapp import ChannelSendError
from platform_backend.channels.wiring import TelegramServices

BUSINESS = UUID("00000000-0000-4000-8000-00000000b001")
SETTINGS = TelegramSettings.model_validate(
    {
        "TELEGRAM_BOT_TOKEN": "7000000001:AAH-test-token-value-xyz",
        "TELEGRAM_WEBHOOK_SECRET": "webhook-secret-123456",
        "TELEGRAM_BUSINESS_ID": str(BUSINESS),
    }
)


def _update(**message):
    base = {
        "message_id": 42,
        "from": {"id": 555, "is_bot": False, "first_name": "Aru", "last_name": "K"},
        "chat": {"id": 555, "type": "private"},
        "date": 1765180800,
        "text": "  Есть ли лампа в наличии?  ",
    }
    base.update(message)
    return {"update_id": 9001, "message": base}


def test_settings_derive_bot_id_and_fall_back_to_whatsapp_business(monkeypatch):
    assert SETTINGS.bot_id == "7000000001"
    fallback = TelegramSettings.model_validate(
        {
            "TELEGRAM_BOT_TOKEN": "7000000001:AAH-test-token-value-xyz",
            "TELEGRAM_WEBHOOK_SECRET": "webhook-secret-123456",
            "WHATSAPP_BUSINESS_ID": str(BUSINESS),
        }
    )
    assert fallback.business_id == BUSINESS


def test_parse_update_extracts_private_text_message():
    message = parse_update(_update())
    assert message is not None
    assert message.provider_message_id == "555:42"
    assert message.external_user_id == "555"
    assert message.display_name == "Aru K"
    assert message.text == "Есть ли лампа в наличии?"
    assert message.message_type == "text"


def test_parse_update_marks_non_text_and_skips_groups_bots_and_garbage():
    photo = parse_update(_update(text=None, photo=[{"file_id": "x"}]))
    assert photo is not None and photo.text is None and photo.message_type == "photo"
    username_only = parse_update(
        _update(**{"from": {"id": 555, "is_bot": False, "first_name": "", "username": "aru"}})
    )
    assert username_only is not None and username_only.display_name == "@aru"
    assert parse_update(_update(chat={"id": -100, "type": "group"})) is None
    assert parse_update(_update(**{"from": {"id": 1, "is_bot": True}})) is None
    assert parse_update({"update_id": 1, "edited_message": {}}) is None
    assert parse_update("not a dict") is None
    assert parse_update({"message": {"chat": {"type": "private"}}}) is None


def test_secret_verification_and_message_keys():
    assert verify_secret("webhook-secret-123456", "webhook-secret-123456")
    assert not verify_secret("webhook-secret-123456", "wrong")
    assert not verify_secret("webhook-secret-123456", None)
    assert split_message_key("555:42") == ("555", 42)
    assert split_message_key("garbage") is None


def test_send_and_edit_call_bot_api_and_fail_closed():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 77}})

    client = TelegramClient(SETTINGS, httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.confirms_delivery is True
    assert client.send_text("555", "Да, есть", reply_to_message_id="555:42") == "555:77"
    client.edit_text("555:77", "Да, есть 3 штуки")
    (send_path, send_body), (edit_path, edit_body) = calls
    assert send_path.endswith("/sendMessage") and send_body["chat_id"] == "555"
    assert send_body["reply_parameters"]["message_id"] == 42
    assert edit_path.endswith("/editMessageText")
    assert edit_body == {"chat_id": "555", "message_id": 77, "text": "Да, есть 3 штуки"}

    def rejected(_: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"ok": False, "description": "bot was blocked"})

    with pytest.raises(ChannelSendError):
        TelegramClient(
            SETTINGS, httpx.Client(transport=httpx.MockTransport(rejected))
        ).send_text("555", "hi")
    with pytest.raises(ChannelSendError):
        client.edit_text("not-a-key", "x")


class RecordingInbox:
    def __init__(self):
        self.handled = []

    def handle(self, account_id, message):
        self.handled.append((account_id, message))
        return None


def _app(inbox):
    app = create_app()
    app.state.telegram_services = TelegramServices(SETTINGS, inbox)
    return app


def test_webhook_requires_secret_and_hands_message_to_inbox():
    inbox = RecordingInbox()
    client = TestClient(_app(inbox))
    body = json.dumps(_update()).encode()
    assert client.post("/webhooks/telegram", content=body).status_code == 403
    assert (
        client.post(
            "/webhooks/telegram",
            content=body,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        ).status_code
        == 403
    )
    response = client.post(
        "/webhooks/telegram",
        content=body,
        headers={"X-Telegram-Bot-Api-Secret-Token": "webhook-secret-123456"},
    )
    assert response.status_code == 200 and response.json() == {"accepted": 1}
    assert inbox.handled[0][0] == "7000000001"
    assert inbox.handled[0][1].text == "Есть ли лампа в наличии?"


def test_webhook_acknowledges_ignored_updates_and_rejects_bad_json():
    inbox = RecordingInbox()
    client = TestClient(_app(inbox))
    headers = {"X-Telegram-Bot-Api-Secret-Token": "webhook-secret-123456"}
    ignored = client.post(
        "/webhooks/telegram", content=b'{"update_id":1,"my_chat_member":{}}', headers=headers
    )
    assert ignored.status_code == 200 and ignored.json() == {"accepted": 0}
    assert client.post("/webhooks/telegram", content=b"{", headers=headers).status_code == 400
    assert inbox.handled == []


def test_webhook_unconfigured_returns_503(monkeypatch):
    from platform_backend.channels import wiring

    wiring.configured_telegram_services.cache_clear()
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    client = TestClient(create_app())
    assert client.post("/webhooks/telegram", content=b"{}").status_code == 503
