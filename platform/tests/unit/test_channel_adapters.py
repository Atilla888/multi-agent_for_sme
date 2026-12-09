"""The messenger adapter layer against payload fixtures; no network, no database.

Fixtures live in tests/unit/fixtures/channels (see the README there for provenance).
"""

import base64
import hashlib
import hmac
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from platform_backend.api.app import create_app
from platform_backend.channels import wiring
from platform_backend.channels.base import (
    NO_EVENTS,
    ChannelAdapter,
    ChannelSendError,
    DeliveryStatus,
    InboundMessage,
)
from platform_backend.channels.generic import (
    GenericChannelConfig,
    GenericWebhookAdapter,
    GenericWebhookClient,
    load_configs,
)
from platform_backend.channels.instagram import (
    InstagramAdapter,
    InstagramClient,
    InstagramSettings,
)
from platform_backend.channels.telegram import TelegramAdapter, TelegramClient, TelegramSettings
from platform_backend.channels.whatsapp import WhatsAppAdapter, WhatsAppClient, WhatsAppSettings
from platform_backend.channels.wiring import ChannelEndpoint, TelegramServices

FIXTURES = Path(__file__).parent / "fixtures" / "channels"
EXAMPLE_CONFIG = Path(__file__).parents[2] / "infra" / "channels" / "channel_webhooks.example.json"
BUSINESS = UUID("00000000-0000-4000-8000-00000000b001")

WHATSAPP = WhatsAppSettings.model_validate(
    {
        "WHATSAPP_VERIFY_TOKEN": "verify-token-1",
        "WHATSAPP_APP_SECRET": "wa-app-secret-1",
        "WHATSAPP_ACCESS_TOKEN": "wa-access-token-1",
        "WHATSAPP_PHONE_NUMBER_ID": "106540352242922",
        "WHATSAPP_BUSINESS_ID": str(BUSINESS),
    }
)
TELEGRAM = TelegramSettings.model_validate(
    {
        "TELEGRAM_BOT_TOKEN": "8000000001:AAH-fixture-token-value",
        "TELEGRAM_WEBHOOK_SECRET": "webhook-secret-123456",
        "TELEGRAM_BUSINESS_ID": str(BUSINESS),
    }
)
INSTAGRAM = InstagramSettings.model_validate(
    {
        "INSTAGRAM_VERIFY_TOKEN": "ig-verify-token",
        "INSTAGRAM_APP_SECRET": "ig-app-secret-1",
        "INSTAGRAM_ACCESS_TOKEN": "IGAA-secret-page-token-value",
        "INSTAGRAM_ACCOUNT_ID": "17841400000000001",
        "INSTAGRAM_BUSINESS_ID": str(BUSINESS),
    }
)
IG_CUSTOMER = "1254459154682919"
IG_ACCOUNT = "17841400000000001"
VIBER_TOKEN = "viber-auth-token-secret-1"  # noqa: S105 - test value
SITECHAT_SECRET = "sitechat-shared-secret-1"  # noqa: S105 - test value

SITECHAT = {
    "slug": "sitechat",
    "channel": "SITECHAT",
    "business_id": str(BUSINESS),
    "account_id": "site-1",
    "auth": {
        "type": "shared-secret",
        "header": "X-Sitechat-Secret",
        "secret_env": "SITECHAT_SECRET",
    },
    "inbound": {
        "events": "events",
        "match": {"kind": "message"},
        "skip_when": ["from_operator"],
        "fields": {
            "message_id": "id",
            "user_id": "visitor.id",
            "display_name": "visitor.name",
            "text": "text",
        },
    },
    "outbound": {
        "url": "https://sitechat.example.com/api/${env:SITECHAT_SECRET}/send",
        "body": {"to": "{to}", "text": "{text}", "quote": "{reply_to}"},
        "confirms_delivery": True,
    },
}


def fixture(path: str) -> dict:
    return json.loads((FIXTURES / path).read_text(encoding="utf-8"))


def raw(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


def meta_signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def secrets_env(monkeypatch):
    monkeypatch.setenv("VIBER_AUTH_TOKEN", VIBER_TOKEN)
    monkeypatch.setenv("SITECHAT_SECRET", SITECHAT_SECRET)


def viber_adapter() -> GenericWebhookAdapter:
    configs = load_configs({"CHANNEL_WEBHOOKS_FILE": str(EXAMPLE_CONFIG)})
    return GenericWebhookAdapter(configs["viber"])


def sitechat_adapter() -> GenericWebhookAdapter:
    return GenericWebhookAdapter(GenericChannelConfig.model_validate(SITECHAT))


# --- the shared contract --------------------------------------------------------------

# (adapter factory, fixture with one customer text message, headers that authenticate it)
CONTRACT = {
    "whatsapp": (
        lambda: WhatsAppAdapter(WHATSAPP),
        "whatsapp/text_message.json",
        lambda body: {"X-Hub-Signature-256": meta_signature("wa-app-secret-1", body)},
    ),
    "telegram": (
        lambda: TelegramAdapter(TELEGRAM),
        "telegram/private_text.json",
        lambda body: {"X-Telegram-Bot-Api-Secret-Token": "webhook-secret-123456"},
    ),
    "instagram": (
        lambda: InstagramAdapter(INSTAGRAM),
        "instagram/text_message.json",
        lambda body: {"X-Hub-Signature-256": meta_signature("ig-app-secret-1", body)},
    ),
    "viber": (
        viber_adapter,
        "viber/message.json",
        lambda body: {
            "X-Viber-Content-Signature": hmac.new(
                VIBER_TOKEN.encode(), body, hashlib.sha256
            ).hexdigest()
        },
    ),
}


@pytest.mark.parametrize("name", sorted(CONTRACT))
def test_every_adapter_honours_the_contract(name, secrets_env):
    factory, path, auth_headers = CONTRACT[name]
    adapter = factory()
    assert isinstance(adapter, ChannelAdapter)
    assert adapter.slug == name and adapter.channel == name.upper()
    assert adapter.business_id == BUSINESS
    body = raw(path)

    headers = httpx.Headers(auth_headers(body))
    assert adapter.authenticate(headers, body)
    assert not adapter.authenticate(httpx.Headers(), body)
    forged = httpx.Headers({key: value[:-2] + "00" for key, value in headers.items()})
    assert not adapter.authenticate(forged, body)
    if name != "telegram":  # Telegram's secret is not bound to the body
        assert not adapter.authenticate(headers, body + b" ")

    events = adapter.parse(json.loads(body))
    assert len(events.messages) == 1 and events.statuses == ()
    account_id, message = events.messages[0]
    assert account_id and message.text and message.message_type == "text"
    json.dumps(adapter.acknowledgement(events))

    for garbage in (None, [], "x", {"object": "page"}, {"entry": "nope"}):
        assert adapter.parse(garbage).messages == ()
    assert callable(adapter.build_sender().send_text)


# --- WhatsApp and Telegram on the shared layer ----------------------------------------


def test_whatsapp_fixtures_map_to_messages_and_statuses():
    adapter = WhatsAppAdapter(WHATSAPP)
    ((account, text),) = adapter.parse(fixture("whatsapp/text_message.json")).messages
    assert account == "106540352242922"
    assert (text.external_user_id, text.display_name, text.text) == (
        "77010000000",
        "Amina",
        "Есть кроссовки 42 размера?",
    )
    ((_, image),) = adapter.parse(fixture("whatsapp/image_message.json")).messages
    assert image.text is None and image.message_type == "image"
    status = adapter.parse(fixture("whatsapp/status_delivered.json"))
    assert status.statuses == (("106540352242922", DeliveryStatus("wamid.OUTBOUND1", "DELIVERED")),)
    assert (
        adapter.handshake(
            {"hub.mode": "subscribe", "hub.verify_token": "verify-token-1", "hub.challenge": "42"}
        )
        == "42"
    )
    assert (
        adapter.handshake({"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42"})
        is None
    )


def test_whatsapp_client_reads_fixture_response():
    client = WhatsAppClient(
        WHATSAPP,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json=fixture("whatsapp/send_response.json"))
            )
        ),
    )
    assert client.send_text("77010000000", "Да") == "wamid.OUTBOUND1"


def test_telegram_fixtures_and_bot_identity():
    adapter = TelegramAdapter(TELEGRAM)
    ((account, message),) = adapter.parse(fixture("telegram/private_text.json")).messages
    assert account == "8000000001"
    assert message.provider_message_id == "7000000001:41"
    assert message.display_name == "Айгерим С."
    ((_, photo),) = adapter.parse(fixture("telegram/private_photo.json")).messages
    assert photo.text is None and photo.message_type == "photo"
    assert adapter.parse(fixture("telegram/group_text.json")) == NO_EVENTS
    assert adapter.acknowledgement(NO_EVENTS) == {"accepted": 0}
    assert not adapter.supports_handshake
    client = TelegramClient(
        TELEGRAM,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json=fixture("telegram/send_response.json"))
            )
        ),
    )
    assert client.send_text("7000000001", "reply") == "7000000001:43"


# --- Instagram Direct -----------------------------------------------------------------


def test_instagram_parses_text_media_echo_read_and_reactions():
    adapter = InstagramAdapter(INSTAGRAM)
    ((account, text),) = adapter.parse(fixture("instagram/text_message.json")).messages
    assert account == IG_ACCOUNT
    assert text.external_user_id == IG_CUSTOMER
    assert text.text == "Hi! Do you ship to Astana?" and text.display_name is None
    assert text.provider_message_id.startswith("aWdfZAG1")

    ((_, image),) = adapter.parse(fixture("instagram/image_message.json")).messages
    assert image.text is None and image.message_type == "image"

    # Our own reply comes back as an echo; it must never be treated as a customer message.
    assert adapter.parse(fixture("instagram/echo.json")) == NO_EVENTS
    assert adapter.parse(fixture("instagram/reaction.json")) == NO_EVENTS

    read = adapter.parse(fixture("instagram/read.json"))
    assert read.messages == ()
    ((status_account, status),) = read.statuses
    assert status_account == IG_ACCOUNT and status.status == "DELIVERED"
    assert status.provider_message_id == fixture("instagram/send_response.json")["message_id"]


def test_instagram_skips_deleted_self_and_malformed_events():
    adapter = InstagramAdapter(INSTAGRAM)
    payload = fixture("instagram/text_message.json")
    event = payload["entry"][0]["messaging"][0]
    for flag in ("is_echo", "is_deleted", "is_self"):
        event["message"][flag] = True
        assert adapter.parse(payload) == NO_EVENTS
        del event["message"][flag]
    event["message"]["mid"] = 123
    assert adapter.parse(payload) == NO_EVENTS
    payload["entry"][0]["messaging"] = ["junk", {"sender": {}}]
    assert adapter.parse(payload) == NO_EVENTS


def test_instagram_send_uses_bearer_header_and_byte_limit():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=fixture("instagram/send_response.json"))

    client = InstagramClient(INSTAGRAM, httpx.Client(transport=httpx.MockTransport(handler)))
    assert client.confirms_delivery is False
    mid = client.send_text(IG_CUSTOMER, "Ж" * 900, reply_to_message_id="ignored")
    assert mid == fixture("instagram/send_response.json")["message_id"]
    request = seen[0]
    assert str(request.url) == "https://graph.facebook.com/v26.0/me/messages"
    assert "IGAA" not in str(request.url)
    assert request.headers["Authorization"] == "Bearer IGAA-secret-page-token-value"
    body = json.loads(request.content)
    assert body["recipient"] == {"id": IG_CUSTOMER}
    assert len(body["message"]["text"].encode("utf-8")) <= 1000
    assert body["message"]["text"] == "Ж" * 500


def test_instagram_send_failures_fail_closed_without_leaking(caplog):
    caplog.set_level(logging.DEBUG)
    rejected = InstagramClient(
        INSTAGRAM,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    400, json=fixture("instagram/send_error_outside_window.json")
                )
            )
        ),
    )
    with pytest.raises(ChannelSendError, match="400"):
        rejected.send_text(IG_CUSTOMER, "late reply")

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}", request=request)

    with pytest.raises(ChannelSendError):
        InstagramClient(INSTAGRAM, httpx.Client(transport=httpx.MockTransport(broken))).send_text(
            IG_CUSTOMER, "hi"
        )
    garbled = InstagramClient(
        INSTAGRAM,
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))),
    )
    with pytest.raises(ChannelSendError):
        garbled.send_text(IG_CUSTOMER, "hi")
    assert "code=10" in caplog.text
    assert "IGAA-secret-page-token-value" not in caplog.text
    assert "outside of allowed window" not in caplog.text


class RecordingInbox:
    def __init__(self, sender=None):
        self.handled = []
        self.statuses = []
        self._sender = sender

    def handle(self, account_id, message):
        self.handled.append((account_id, message))

    def record_status(self, account_id, status):
        self.statuses.append((account_id, status))
        return True


def test_instagram_webhook_route_end_to_end():
    inbox = RecordingInbox()
    app = create_app()
    app.state.channels = {"instagram": ChannelEndpoint(InstagramAdapter(INSTAGRAM), inbox)}
    client = TestClient(app)
    verified = client.get(
        "/webhooks/instagram",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "ig-verify-token",
            "hub.challenge": "c-1",
        },
    )
    assert verified.status_code == 200 and verified.text == "c-1"
    assert client.get("/webhooks/instagram", params={"hub.mode": "subscribe"}).status_code == 403

    body = raw("instagram/text_message.json")
    unsigned = client.post("/webhooks/instagram", content=body)
    assert unsigned.status_code == 403 and unsigned.json() == {"code": "INVALID_SIGNATURE"}
    for path in ("instagram/text_message.json", "instagram/echo.json", "instagram/read.json"):
        body = raw(path)
        response = client.post(
            "/webhooks/instagram",
            content=body,
            headers={"X-Hub-Signature-256": meta_signature("ig-app-secret-1", body)},
        )
        assert response.status_code == 200
    assert [account for account, _ in inbox.handled] == [IG_ACCOUNT]
    assert inbox.handled[0][1].text == "Hi! Do you ship to Astana?"
    assert len(inbox.statuses) == 1


def test_instagram_unconfigured_returns_503(monkeypatch):
    wiring.configured_instagram_endpoint.cache_clear()
    for name in ("INSTAGRAM_VERIFY_TOKEN", "INSTAGRAM_APP_SECRET", "INSTAGRAM_ACCESS_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app())
    assert client.post("/webhooks/instagram", content=b"{}").status_code == 503
    assert client.get("/webhooks/instagram").status_code == 503


# --- generic config-driven adapter ----------------------------------------------------


def test_viber_example_config_parses_messages_statuses_and_ignores_the_rest(secrets_env):
    adapter = viber_adapter()
    ((account, message),) = adapter.parse(fixture("viber/message.json")).messages
    assert account == "viber-shop-bot"
    assert message == InboundMessage(
        "5741311803571721087", "01234567890A=", "Данияр", "Сколько стоит доставка?", "text"
    )
    ((_, picture),) = adapter.parse(fixture("viber/picture.json")).messages
    assert picture.text is None and picture.message_type == "picture"
    delivered = adapter.parse(fixture("viber/delivered.json"))
    assert delivered.messages == ()
    assert delivered.statuses == (
        ("viber-shop-bot", DeliveryStatus("4912661846655238145", "DELIVERED")),
    )
    # Viber's own webhook registration call is authenticated and acknowledged, not processed.
    assert adapter.parse(fixture("viber/webhook_check.json")) == NO_EVENTS


def test_viber_send_fills_template_resolves_env_and_checks_success(secrets_env, caplog):
    caplog.set_level(logging.DEBUG)
    seen = []
    replies = [fixture("viber/send_response.json"), fixture("viber/send_refused.json")]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=replies.pop(0))

    adapter = viber_adapter()
    client = GenericWebhookClient(
        adapter.config, httpx.Client(transport=httpx.MockTransport(handler))
    )
    # A placeholder inside customer-visible text must reach the customer verbatim.
    assert client.send_text("01234567890A=", "Цена {to} и {text}") == "4912661846655238145"
    request = seen[0]
    assert str(request.url) == "https://chatapi.viber.com/pa/send_message"
    assert request.headers["X-Viber-Auth-Token"] == VIBER_TOKEN
    assert json.loads(request.content) == {
        "receiver": "01234567890A=",
        "type": "text",
        "text": "Цена {to} и {text}",
        "sender": {"name": "Shop"},
    }
    with pytest.raises(ChannelSendError, match="refused"):
        client.send_text("01234567890A=", "second")
    assert VIBER_TOKEN not in caplog.text


def test_generic_send_failures_never_log_secrets(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("SITECHAT_SECRET", SITECHAT_SECRET)
    config = GenericChannelConfig.model_validate(SITECHAT)

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}", request=request)

    with pytest.raises(ChannelSendError):
        GenericWebhookClient(config, httpx.Client(transport=httpx.MockTransport(broken))).send_text(
            "v-77", "hi"
        )
    rejected = GenericWebhookClient(
        config,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(500, text=str(request.url))
            )
        ),
    )
    with pytest.raises(ChannelSendError, match="500"):
        rejected.send_text("v-77", "hi")
    monkeypatch.delenv("SITECHAT_SECRET")
    with pytest.raises(ChannelSendError, match="not configured"):
        rejected.send_text("v-77", "hi")
    assert "SITECHAT_SECRET" in caplog.text  # the variable's name helps the operator...
    assert SITECHAT_SECRET not in caplog.text  # ...its value never appears


def test_shared_secret_adapter_reads_event_lists_and_skips_operators(secrets_env):
    adapter = sitechat_adapter()
    assert adapter.auth_failure_code == "INVALID_SECRET"
    body = raw("sitechat/batch.json")
    assert adapter.authenticate(httpx.Headers({"X-Sitechat-Secret": SITECHAT_SECRET}), body)
    assert not adapter.authenticate(httpx.Headers({"X-Sitechat-Secret": "nope"}), body)
    events = adapter.parse(json.loads(body))
    assert [(account, m.provider_message_id, m.text) for account, m in events.messages] == [
        ("site-1", "sc-1001", "Hello from the website"),
        ("site-1", "sc-1002", None),
    ]
    assert events.messages[0][1].display_name == "Guest 77"
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    client = GenericWebhookClient(
        adapter.config, httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert client.confirms_delivery is True
    assert client.send_text("v-77", "hi", reply_to_message_id="sc-1001").startswith("sitechat:")
    assert json.loads(seen[0].content) == {"to": "v-77", "text": "hi", "quote": "sc-1001"}


def test_hmac_base64_and_prefix_modes(secrets_env):
    config = dict(
        SITECHAT,
        auth={
            "type": "hmac-sha1",
            "header": "X-Signature",
            "secret_env": "SITECHAT_SECRET",
            "prefix": "sha1=",
            "encoding": "base64",
        },
    )
    adapter = GenericWebhookAdapter(GenericChannelConfig.model_validate(config))
    body = b'{"events":[]}'
    digest = base64.b64encode(
        hmac.new(SITECHAT_SECRET.encode(), body, hashlib.sha1).digest()
    ).decode()
    assert adapter.authenticate(httpx.Headers({"X-Signature": "sha1=" + digest}), body)
    assert not adapter.authenticate(httpx.Headers({"X-Signature": digest}), body)


@pytest.mark.parametrize(
    "change",
    [
        {"slug": "whatsapp"},
        {"channel": "INSTAGRAM"},
        {"channel": "viber"},
        {"slug": "Bad Slug"},
        {"auth": {"type": "none"}},
        {"secret": "inline-secrets-are-not-a-field"},
        {"outbound": dict(SITECHAT["outbound"], method="DELETE")},
    ],
)
def test_invalid_generic_configs_are_rejected(change):
    with pytest.raises(ValidationError):
        GenericChannelConfig.model_validate(dict(SITECHAT, **change))


def test_status_map_must_name_inbox_statuses_and_slugs_must_be_unique():
    bad_status = dict(
        SITECHAT,
        statuses={"fields": {"message_id": "id", "status": "s"}, "map": {"ok": "READ"}},
    )
    with pytest.raises(ValidationError):
        GenericChannelConfig.model_validate(bad_status)
    with pytest.raises(ValueError, match="duplicate"):
        load_configs({"CHANNEL_WEBHOOKS": json.dumps([SITECHAT, SITECHAT])})
    with pytest.raises(ValueError, match="list"):
        load_configs({"CHANNEL_WEBHOOKS": "{}"})
    assert load_configs({}) == {}


def test_generic_webhook_route_and_unknown_or_unconfigured_channels(monkeypatch, secrets_env):
    inbox = RecordingInbox()
    app = create_app()
    app.state.channels = {"viber": ChannelEndpoint(viber_adapter(), inbox)}
    client = TestClient(app)
    body = raw("viber/message.json")
    signature = hmac.new(VIBER_TOKEN.encode(), body, hashlib.sha256).hexdigest()
    assert client.post("/webhooks/viber", content=body).status_code == 403
    response = client.post(
        "/webhooks/viber", content=body, headers={"X-Viber-Content-Signature": signature}
    )
    assert response.status_code == 200
    assert response.json() == {"accepted": {"messages": 1, "statuses": 0}}
    assert inbox.handled[0][1].external_user_id == "01234567890A="
    assert client.get("/webhooks/viber").status_code == 405
    bad_json = b"{"
    bad_signature = hmac.new(VIBER_TOKEN.encode(), bad_json, hashlib.sha256).hexdigest()
    assert (
        client.post(
            "/webhooks/viber",
            content=bad_json,
            headers={"X-Viber-Content-Signature": bad_signature},
        ).status_code
        == 400
    )
    assert client.post("/webhooks/viber", content=b"x" * (256 * 1024 + 1)).status_code == 413

    # Without app wiring: unknown slugs are 404, configured-but-missing secrets are 503.
    wiring.generic_adapters.cache_clear()
    wiring.configured_generic_endpoint.cache_clear()
    monkeypatch.setenv("CHANNEL_WEBHOOKS_FILE", str(EXAMPLE_CONFIG))
    monkeypatch.delenv("VIBER_AUTH_TOKEN")
    try:
        bare = TestClient(create_app())
        assert bare.post("/webhooks/line", content=b"{}").status_code == 404
        assert bare.post("/webhooks/viber", content=b"{}").status_code == 503
        assert bare.post("/webhooks/NOT_A_SLUG", content=b"{}").status_code == 422
    finally:
        wiring.generic_adapters.cache_clear()
        wiring.configured_generic_endpoint.cache_clear()


# --- staff replies find the right sender ----------------------------------------------


def test_staff_sender_lookup_by_stored_channel_name(monkeypatch, secrets_env):
    ig_sender = object()
    tg_sender = object()
    viber_sender = object()
    state = SimpleNamespace(
        channels={
            "instagram": ChannelEndpoint(InstagramAdapter(INSTAGRAM), RecordingInbox(ig_sender)),
            "viber": ChannelEndpoint(viber_adapter(), RecordingInbox(viber_sender)),
        },
        telegram_services=TelegramServices(TELEGRAM, RecordingInbox(tg_sender)),
    )
    assert wiring.sender_for_channel(state, "INSTAGRAM") is ig_sender
    assert wiring.sender_for_channel(state, "TELEGRAM") is tg_sender
    assert wiring.sender_for_channel(state, "VIBER") is viber_sender
    assert wiring.sender_for_channel(state, "WEB") is None

    # Nothing wired: the client alone is built from the environment, no agent stack needed.
    monkeypatch.setattr(wiring, "_environment_senders", {})
    for name, value in {
        "INSTAGRAM_VERIFY_TOKEN": "ig-verify-token",
        "INSTAGRAM_APP_SECRET": "ig-app-secret-1",
        "INSTAGRAM_ACCESS_TOKEN": "IGAA-secret-page-token-value",
        "INSTAGRAM_ACCOUNT_ID": IG_ACCOUNT,
        "INSTAGRAM_BUSINESS_ID": str(BUSINESS),
    }.items():
        monkeypatch.setenv(name, value)
    assert isinstance(wiring.sender_for_channel(SimpleNamespace(), "INSTAGRAM"), InstagramClient)
    monkeypatch.delenv("INSTAGRAM_ACCESS_TOKEN")
    monkeypatch.setattr(wiring, "_environment_senders", {})
    with pytest.raises(ValueError):
        wiring.sender_for_channel(SimpleNamespace(), "INSTAGRAM")
