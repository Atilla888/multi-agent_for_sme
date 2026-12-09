"""The OData reader against a mocked УТ 11 publication, plus connection settings rules."""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import SecretStr, ValidationError

from platform_backend.integrations.onec.config import (
    ConnectionSettings,
    resolve_secret,
    validate_base_url,
)
from platform_backend.integrations.onec.mapping import MappingOptions, plan_sync
from platform_backend.integrations.onec.models import DocumentKind, OneCError
from platform_backend.integrations.onec.odata import ODataClient, ODataProfile, read_odata
from tests.onec_support import ODATA_BASE, ODATA_PASSWORD, ODATA_USER, ODataMock

NB = "11110000-0000-4000-8000-000000000001"
NB_40 = f"{NB}#22220000-0000-4000-8000-000000000040"
INSOLES = "11110000-0000-4000-8000-000000000002"


def _client(mock: ODataMock, password: str = ODATA_PASSWORD, page: int = 2) -> ODataClient:
    return ODataClient(
        ODATA_BASE, ODATA_USER, SecretStr(password), page_size=page, transport=mock.transport()
    )


def test_reads_catalogue_prices_stock_and_documents_with_paging() -> None:
    mock = ODataMock()
    with _client(mock) as client:
        snapshot = read_odata(client, ODataProfile(), documents_since=date(2026, 1, 1))

    assert set(snapshot.products) == {
        NB,
        INSOLES,
        "11110000-0000-4000-8000-000000000003",
        "11110000-0000-4000-8000-000000000004",
    }  # the folder is skipped
    assert snapshot.products[NB].article == "NB574"
    assert snapshot.products[INSOLES].unit == "пар"
    assert snapshot.products["11110000-0000-4000-8000-000000000003"].deleted
    assert snapshot.products["11110000-0000-4000-8000-000000000004"].is_service

    offer = snapshot.offers[NB_40]
    assert offer.characteristics == (("Характеристика", "40, серый"),)
    assert dict(offer.stock_by_warehouse) == {
        "33330000-0000-4000-8000-000000000001": Decimal(2),
        "33330000-0000-4000-8000-000000000002": Decimal(6),
    }
    assert {(p.amount, p.currency) for p in offer.prices} == {
        (Decimal(54990), "KZT"),
        (Decimal(3100), "руб."),
    }
    assert snapshot.documents["77770000-0000-4000-8000-000000000001"].kind is DocumentKind.SALE
    assert snapshot.documents["88880000-0000-4000-8000-000000000001"].kind is DocumentKind.ORDER
    # Only counterparties referenced by documents are read into the snapshot.
    assert set(snapshot.counterparties) == {
        "66660000-0000-4000-8000-000000000001",
        "66660000-0000-4000-8000-000000000002",
    }
    assert snapshot.counterparties["66660000-0000-4000-8000-000000000001"].contact == (
        "+7 777 123 45 67"
    )

    catalogue_pages = [r for r in mock.requests if "Catalog_Номенклатура" in r.url.path]
    assert [r.url.params["$skip"] for r in catalogue_pages] == ["0", "2", "4"]
    sales = next(r for r in mock.requests if "РеализацияТоваровУслуг" in r.url.path)
    assert sales.url.params["$filter"] == "Date ge datetime'2026-01-01T00:00:00'"
    assert "%D0%9D%D0%BE%D0%BC" in str(catalogue_pages[0].url)  # Cyrillic is percent-encoded


def test_odata_plan_uses_retail_price_and_skips_services() -> None:
    with _client(ODataMock(), page=50) as client:
        snapshot = read_odata(client, ODataProfile())
    plan = plan_sync(snapshot, MappingOptions())
    products = {item.key: item for item in plan.products}
    assert products[NB_40].sku == "NB574-40-серый"
    assert products[NB_40].name == "Кроссовки New Balance 574 (40, серый)"
    assert (products[NB_40].price, products[NB_40].currency) == (Decimal("54990.0000"), "KZT")
    assert products[INSOLES].sku == "00-00000102"  # no Артикул: the 1C code
    assert products[INSOLES].price == Decimal("8990.5000")
    assert "11110000-0000-4000-8000-000000000004" not in products
    stock = {item.key: item.quantity for item in plan.stock}
    assert stock[NB_40] == Decimal("8.0000") and stock[INSOLES] == Decimal("12.5000")
    statuses = {order.number: order.status.value for order in plan.orders}
    assert statuses == {
        "ДП00-000045": "CONFIRMED",
        "ДП00-000046": "CONFIRMED",
        "ДП00-000047": "NEEDS_ATTENTION",
        "ЗК00-000012": "CREATED",
    }
    first = next(order for order in plan.orders if order.number == "ДП00-000045")
    assert len(first.lines) == 2  # the dry-cleaning service line is dropped


def test_price_type_filter_and_unknown_price_type() -> None:
    with _client(ODataMock(), page=50) as client:
        snapshot = read_odata(client, ODataProfile(), price_type_name="Розничная")
    assert all(len(offer.prices) <= 1 for offer in snapshot.offers.values())
    with _client(ODataMock(), page=50) as client, pytest.raises(OneCError, match="Оптовая"):
        read_odata(client, ODataProfile(), price_type_name="Оптовая")


def test_wrong_password_and_missing_entity_set_are_safe_errors() -> None:
    with _client(ODataMock(), password="wrong") as client:
        with pytest.raises(OneCError) as failure:
            read_odata(client, ODataProfile())
    assert "credentials" in str(failure.value)
    assert "wrong" not in str(failure.value) and ODATA_PASSWORD not in str(failure.value)

    profile = ODataProfile(prices="InformationRegister_ЦеныНоменклатуры25/SliceLast()")
    with _client(ODataMock(), page=50) as client, pytest.raises(OneCError, match="composition"):
        read_odata(client, profile)


def test_documents_can_be_switched_off() -> None:
    mock = ODataMock()
    with _client(mock, page=50) as client:
        snapshot = read_odata(client, ODataProfile(), include_documents=False)
    assert snapshot.documents == {}
    assert not any("Document_" in request.url.path for request in mock.requests)


def test_secret_reference_reads_only_onec_variables(monkeypatch) -> None:
    monkeypatch.setenv("ONEC_SHOP_PASSWORD", "x-1")
    assert resolve_secret("env:ONEC_SHOP_PASSWORD").get_secret_value() == "x-1"
    assert "x-1" not in repr(resolve_secret("env:ONEC_SHOP_PASSWORD"))
    for reference in ("env:DATABASE_URL", "ONEC_SHOP_PASSWORD", "file:/etc/passwd", None):
        with pytest.raises(OneCError):
            resolve_secret(reference)
    with pytest.raises(OneCError, match="not set"):
        resolve_secret("env:ONEC_MISSING")
    with pytest.raises(ValidationError):
        ConnectionSettings(secret_reference="env:ANTHROPIC_API_KEY")
    with pytest.raises(ValidationError):
        ConnectionSettings(password="plain")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "url",
    [
        "http://1c.example.kz/trade",
        "https://user:pw@1c.example.kz/trade",
        "https://1c.example.kz/trade?x=1",
        "https://127.0.0.1/trade",
        "https://10.0.0.5/trade",
        "https://169.254.169.254/latest",
        "ftp://1c.example.kz",
    ],
)
def test_base_url_rules(url: str, monkeypatch) -> None:
    monkeypatch.delenv("ONEC_ALLOW_PRIVATE_NETWORK", raising=False)
    monkeypatch.delenv("ONEC_ALLOW_LOCAL_HTTP", raising=False)
    with pytest.raises(OneCError):
        validate_base_url(url)


def test_public_https_url_is_accepted(monkeypatch) -> None:
    monkeypatch.setattr(
        "socket.getaddrinfo", lambda *_a, **_k: [(2, 1, 6, "", ("93.184.216.34", 0))]
    )
    assert validate_base_url("https://1c.example.kz/trade/") == "https://1c.example.kz/trade"
