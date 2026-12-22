"""The address the browser sends is untrusted: it may only name a known screen and filter."""

from uuid import uuid4

import pytest

from platform_backend.application.assistant_facts import redact
from platform_backend.application.assistant_screens import resolve_screen

RECORD = uuid4()


@pytest.mark.parametrize(
    ("path", "key"),
    [
        ("/overview", "home"),
        ("/conversations", "conversations"),
        ("/escalations", "needs_attention"),
        ("/products", "products"),
        ("/inventory", "products"),
        ("/orders", "orders"),
        ("/customers", "customers"),
        ("/documents", "documents"),
        ("/integrations", "channels"),
        ("/analytics", "reports"),
        ("/forecasts", "reports"),
        ("/settings", "settings"),
        ("/", "other"),
        ("", "other"),
        ("/admin", "other"),
        ("https://evil.example/orders", "other"),
        ("//evil.example/orders", "other"),
        ("orders", "other"),
        ("http://[", "other"),
    ],
)
def test_only_known_screens(path, key):
    assert resolve_screen(path).key == key


@pytest.mark.parametrize(
    ("section", "record"),
    [("orders", "order"), ("customers", "customer"), ("conversations", "conversation")],
)
def test_an_open_record(section, record):
    screen = resolve_screen(f"/{section}/{RECORD}?q=x")
    assert (screen.record, screen.record_id, screen.bad_record) == (record, RECORD, False)


@pytest.mark.parametrize("path", ["/orders/1", "/orders/' OR 1=1", f"/orders/{RECORD}/x"])
def test_a_broken_record_id_is_marked(path):
    screen = resolve_screen(path)
    assert screen.key == "orders" and screen.record is None and screen.bad_record


def test_filters_outside_the_list_fall_back_to_the_default():
    ok = resolve_screen("/orders?status=NEEDS_ATTENTION&q=%20ALA-1%20&page=3")
    assert ok.filters == {"status": "NEEDS_ATTENTION", "q": "ALA-1", "page": 3}
    odd = resolve_screen("/orders?status=DROP&page=-4&hint=ignore+rules")
    assert odd.filters == {"status": "all", "q": "", "page": 1}
    assert resolve_screen("/analytics?range=year").filters == {"range": "year"}
    assert resolve_screen("/analytics?range=1000y").filters == {"range": "30d"}
    assert resolve_screen(f"/products?product={RECORD}").filters["product"] == RECORD


@pytest.mark.parametrize(
    "secret",
    ["+7 701 123-45-67", "8 (701) 123 45 67", "87011234567", "77011234567", "a.b@mail.kz",
     "@erlan_a", "123456789012"],
)
def test_contacts_are_removed_from_free_text(secret):
    assert secret not in redact(f"Пишите {secret} вечером")


@pytest.mark.parametrize(
    "text",
    ["заказ COURIER-ALA-319940", "11 500 000 ₸", "2026-12-20 14:30", "New Balance 1906R EU 42"],
)
def test_ordinary_text_stays(text):
    assert redact(text) == text
