"""Channels an owner connects in the app: key checks, encrypted storage, cards and webhooks."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from platform_backend.api import channels as channel_api
from platform_backend.channels import accounts, secrets
from platform_backend.channels import instagram_accounts as instagram

BUSINESS = uuid4()


@pytest.fixture(autouse=True)
def secrets_key(monkeypatch):
    monkeypatch.setenv("CHANNEL_SECRETS_KEY", "unit-test-key-" + "x" * 40)
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_keys_are_sealed_and_open_only_with_the_key(monkeypatch):
    reference = secrets.seal({"bot_token": "123:abc"})
    assert reference.startswith("enc:v1:") and "123:abc" not in reference
    assert secrets.open_sealed(reference) == {"bot_token": "123:abc"}
    monkeypatch.setenv("CHANNEL_SECRETS_KEY", "another-key-" + "y" * 40)
    with pytest.raises(secrets.SecretsUnavailable):
        secrets.open_sealed(reference)
    monkeypatch.delenv("CHANNEL_SECRETS_KEY")
    with pytest.raises(secrets.SecretsUnavailable):
        secrets.seal({"a": "b"})


def test_telegram_token_is_checked_with_get_me():
    def ok(request):
        assert request.url.path.endswith("/getMe")
        return httpx.Response(200, json={"ok": True, "result": {"id": 777, "username": "shop_bot"}})

    bot_id, stored = accounts.check_telegram(_client(ok), {"bot_token": "777:secret"})
    assert bot_id == "777" and stored["label"] == "@shop_bot" and len(stored["webhook_secret"]) > 20

    def rejected(request):
        return httpx.Response(401, json={"ok": False, "error_code": 401})

    with pytest.raises(accounts.ConnectFailure) as failure:
        accounts.check_telegram(_client(rejected), {"bot_token": "777:wrong"})
    assert failure.value.code == "INVALID_TOKEN"
    with pytest.raises(accounts.ConnectFailure):
        accounts.check_telegram(_client(ok), {"bot_token": "no-colon"})


def test_whatsapp_and_instagram_keys_are_checked_with_meta():
    def number(request):
        assert request.headers["authorization"] == "Bearer wa-token"
        return httpx.Response(200, json={"display_phone_number": "+7 701 000 00 00", "id": "123"})

    number_id, stored = accounts.check_whatsapp(
        _client(number), {"phone_number_id": "123", "access_token": "wa-token", "app_secret": "s"}
    )
    assert number_id == "123" and stored["label"] == "+7 701 000 00 00" and stored["verify_token"]

    def bad(request):
        return httpx.Response(400, json={"error": {"message": "Invalid OAuth access token"}})

    with pytest.raises(accounts.ConnectFailure) as failure:
        accounts.check_whatsapp(
            _client(bad), {"phone_number_id": "123", "access_token": "x", "app_secret": "s"}
        )
    assert failure.value.code == "INVALID_TOKEN"

    def me(request):
        assert request.url.host == "graph.instagram.com"
        return httpx.Response(200, json={"data": [{"user_id": "1789", "username": "sneakers.kz"}]})

    account_id, stored = accounts.check_instagram(
        _client(me), {"access_token": "ig", "app_secret": "s"}
    )
    assert account_id == "1789" and stored["label"] == "@sneakers.kz"


def test_cards_show_account_and_meta_setup(monkeypatch):
    now = datetime(2026, 12, 10, tzinfo=UTC)
    rows = [
        {
            "id": uuid4(),
            "channel": "WHATSAPP",
            "provider_account_id": "123",
            "enabled": True,
            "updated_at": now,
            "last_message_at": None,
            "secret_reference": secrets.seal(
                {
                    "access_token": "wa-access-secret",
                    "app_secret": "wa-app-secret",
                    "verify_token": "vt",
                    "label": "+7 701",
                }
            ),
        }
    ]
    cards = {item["channel"]: item for item in accounts.describe(BUSINESS, rows)}
    assert set(cards) == {"TELEGRAM", "WHATSAPP", "INSTAGRAM"}
    assert cards["TELEGRAM"]["connected"] is False
    assert cards["WHATSAPP"]["account"] == "+7 701"
    assert cards["WHATSAPP"]["setup"] == {"callback_url": None, "verify_token": "vt"}
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://shop.example.com/")
    cards = {item["channel"]: item for item in accounts.describe(BUSINESS, rows)}
    assert cards["WHATSAPP"]["setup"]["callback_url"] == (
        f"https://shop.example.com/webhooks/whatsapp/{BUSINESS}"
    )
    card = json.dumps(cards["WHATSAPP"], default=str)
    assert "wa-access-secret" not in card and "wa-app-secret" not in card


def test_instagram_webhook_parsing_skips_echoes():
    payload = {
        "object": "instagram",
        "entry": [
            {
                "id": "1789",
                "messaging": [
                    {
                        "sender": {"id": "555"},
                        "recipient": {"id": "1789"},
                        "message": {"mid": "m1", "text": " Есть 42 размер? "},
                    },
                    {
                        "sender": {"id": "1789"},
                        "recipient": {"id": "555"},
                        "message": {"mid": "m2", "text": "Да", "is_echo": True},
                    },
                    {
                        "sender": {"id": "556"},
                        "recipient": {"id": "1789"},
                        "message": {"mid": "m3", "attachments": [{"type": "image"}]},
                    },
                ],
            }
        ],
    }
    parsed = instagram.parse_webhook(payload)
    assert [(account, m.provider_message_id, m.text) for account, m in parsed] == [
        ("1789", "m1", "Есть 42 размер?"),
        ("1789", "m3", None),
    ]
    assert instagram.parse_webhook({"object": "page"}) == ()


def test_instagram_reply_goes_to_the_account_messages_edge():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        captured["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={"recipient_id": "555", "message_id": "out-1"})

    client = instagram.InstagramClient("1789", "ig-token", _client(handler))
    assert client.send_text("555", "Здравствуйте!" * 200) == "out-1"
    assert captured["url"] == "https://graph.instagram.com/v27.0/1789/messages"
    assert captured["auth"] == "Bearer ig-token"
    assert captured["body"]["recipient"] == {"id": "555"}
    assert len(captured["body"]["message"]["text"].encode("utf-8")) <= 1000


class FakeInbox:
    def __init__(self):
        self.handled = []

    def handle(self, provider_id, message):
        self.handled.append((provider_id, message.text))

    def record_status(self, provider_id, status):
        pass


class FakeRegistry:
    def __init__(self):
        self.inbox = FakeInbox()

    def inbox_for(self, account):
        return self.inbox


def _webhook_app(monkeypatch, account):
    monkeypatch.setattr(channel_api, "_account", lambda request, business_id, channel: account)
    app = FastAPI()
    app.include_router(channel_api.router)
    registry = FakeRegistry()
    app.state.channel_registry = registry
    return TestClient(app), registry


def test_meta_webhook_checks_verify_token_and_signature(monkeypatch):
    account = accounts.ChannelAccount(
        BUSINESS,
        uuid4(),
        "INSTAGRAM",
        "1789",
        {"access_token": "t", "app_secret": "app-secret", "verify_token": "vt-123"},
    )
    client, registry = _webhook_app(monkeypatch, account)
    url = f"/webhooks/instagram/{BUSINESS}"
    ok = client.get(
        url, params={"hub.mode": "subscribe", "hub.verify_token": "vt-123", "hub.challenge": "42"}
    )
    assert ok.status_code == 200 and ok.text == "42"
    assert (
        client.get(
            url, params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"}
        ).status_code
        == 403
    )

    body = json.dumps(
        {
            "object": "instagram",
            "entry": [
                {
                    "id": "1789",
                    "messaging": [
                        {"sender": {"id": "555"}, "message": {"mid": "m1", "text": "Привет"}}
                    ],
                }
            ],
        }
    ).encode()
    signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
    assert (
        client.post(url, content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code
        == 403
    )
    response = client.post(url, content=body, headers={"X-Hub-Signature-256": signature})
    assert response.json() == {"accepted": 1}
    assert registry.inbox.handled == [("1789", "Привет")]


def test_telegram_webhook_needs_the_stored_secret(monkeypatch):
    account = accounts.ChannelAccount(
        BUSINESS, uuid4(), "TELEGRAM", "777", {"bot_token": "777:x", "webhook_secret": "s" * 32}
    )
    client, registry = _webhook_app(monkeypatch, account)
    update = {
        "update_id": 1,
        "message": {
            "message_id": 5,
            "chat": {"id": 9, "type": "private"},
            "from": {"id": 9, "first_name": "Айгерим"},
            "text": "Цена?",
        },
    }
    url = f"/webhooks/telegram/{BUSINESS}"
    assert client.post(url, json=update).status_code == 403
    response = client.post(url, json=update, headers={"X-Telegram-Bot-Api-Secret-Token": "s" * 32})
    assert response.json() == {"accepted": 1}
    assert registry.inbox.handled == [("777", "Цена?")]


def test_unconnected_business_webhook_is_not_found(monkeypatch):
    client, _ = _webhook_app(monkeypatch, None)
    assert client.post(f"/webhooks/whatsapp/{BUSINESS}", content=b"{}").status_code == 404
