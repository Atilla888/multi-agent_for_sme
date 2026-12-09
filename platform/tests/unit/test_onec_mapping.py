"""Mapping 1C snapshots onto platform products, stock, customers and orders."""

from datetime import datetime
from decimal import Decimal

import pytest

from platform_backend.domain.models import OrderStatus
from platform_backend.integrations.onec.commerceml import read_package
from platform_backend.integrations.onec.mapping import (
    RETAIL_CUSTOMER_KEY,
    MappingOptions,
    normalize_currency,
    plan_sync,
)
from platform_backend.integrations.onec.models import (
    DocumentKind,
    OneCDocument,
    OneCDocumentLine,
    OneCSnapshot,
)
from tests.onec_support import COMMERCEML, package_files

NIKE_42 = "c0ffee00-0000-4000-8000-000000000001#f00d0000-0000-4000-8000-000000000042"
NIKE_43 = "c0ffee00-0000-4000-8000-000000000001#f00d0000-0000-4000-8000-000000000043"
CREAM = "c0ffee00-0000-4000-8000-000000000003"
LACES = "c0ffee00-0000-4000-8000-000000000004"
OLD = "c0ffee00-0000-4000-8000-000000000006"
SOCKS = "c0ffee00-0000-4000-8000-0000000000aa"


@pytest.fixture()
def plan():
    return plan_sync(read_package(package_files()), MappingOptions())


def test_one_platform_product_per_variant(plan) -> None:
    products = {item.key: item for item in plan.products}
    assert set(products) == {
        NIKE_42,
        NIKE_43,
        "c0ffee00-0000-4000-8000-000000000002#f00d0000-0000-4000-8000-000000000141",
        CREAM,
        LACES,
        OLD,
        SOCKS,
    }
    nike = products[NIKE_42]
    assert (nike.sku, nike.name) == ("AM90-42-белый", "Кроссовки Nike Air Max 90 (42, белый)")
    assert (nike.price, nike.currency, nike.active) == (Decimal("45990.0000"), "KZT", True)
    assert products[NIKE_43].currency == "KZT"  # "тг"
    # 5 000 тг per pack of 2: the platform keeps the base-unit price.
    assert (products[CREAM].price, products[CREAM].currency) == (Decimal("2500.0000"), "KZT")
    assert (products[LACES].price, products[LACES].active) == (None, None)
    assert products[OLD].active is False  # Статус="Удален"
    assert products[SOCKS].auto_created and products[SOCKS].active is False
    assert all("Доставка" not in item.name for item in plan.products)


def test_stock_sums_warehouses_and_clamps_negative(plan) -> None:
    stock = {item.key: item.quantity for item in plan.stock}
    assert stock[NIKE_42] == Decimal("7.0000")
    assert stock[NIKE_43] == Decimal("2.0000")
    assert stock[CREAM] == Decimal("0.0000")
    assert any("negative stock" in warning for warning in plan.warnings)


def test_warehouse_and_price_type_selection() -> None:
    snapshot = read_package(package_files())
    plan = plan_sync(snapshot, MappingOptions(price_type="Оптовая", warehouses=("Склад Алатау",)))
    products = {item.key: item for item in plan.products}
    stock = {item.key: item.quantity for item in plan.stock}
    assert products[NIKE_42].price == Decimal("39000.0000")
    assert products[NIKE_43].price is None  # no wholesale price: keep the current one
    assert stock[NIKE_42] == Decimal("4.0000")
    assert stock[CREAM] == Decimal("0.0000")  # only stocked in the other warehouse


def test_documents_become_orders_with_statuses(plan) -> None:
    orders = {item.number: item for item in plan.orders}
    assert set(orders) == {"УТ-000123", "УТ-000124", "ЧК-000981"}
    first = orders["УТ-000123"]
    assert first.status is OrderStatus.CONFIRMED
    assert first.local_time == datetime(2026, 11, 3, 14, 22, 10)
    assert [(line.product_key, line.quantity) for line in first.lines] == [
        (NIKE_42, Decimal("1.0000")),
        (CREAM, Decimal("2.0000")),
    ]
    assert orders["УТ-000124"].status is OrderStatus.NEEDS_ATTENTION
    receipt = orders["ЧК-000981"]
    assert receipt.customer_key == RETAIL_CUSTOMER_KEY
    assert {line.product_key: line.quantity for line in receipt.lines}[NIKE_43] == Decimal(2)
    assert plan.skipped == 2  # the Товар without Ид and the return document
    customers = {item.key: item for item in plan.customers}
    assert customers["ca11e000-0000-4000-8000-000000000002"].display_name == 'ИП "Айгерим Спорт"'
    assert RETAIL_CUSTOMER_KEY in customers


def test_change_only_package_keeps_names_and_skus() -> None:
    changes = read_package(
        [("offers_changes.xml", (COMMERCEML / "offers_changes.xml").read_bytes())]
    )
    plan = plan_sync(changes, MappingOptions())
    (product,) = plan.products
    assert (product.key, product.sku) == (NIKE_42, "AM90-42-белый")
    assert product.name == "Кроссовки Nike Air Max 90 (42, белый)"
    assert product.price == Decimal("47990.0000")


def test_content_hash_is_stable_and_sensitive() -> None:
    first = plan_sync(read_package(package_files()), MappingOptions())
    second = plan_sync(read_package(package_files()), MappingOptions())
    assert [p.content_hash for p in first.products] == [p.content_hash for p in second.products]
    assert [o.content_hash for o in first.orders] == [o.content_hash for o in second.orders]
    other = plan_sync(read_package(package_files()), MappingOptions(price_type="Оптовая"))
    assert first.products[0].content_hash != other.products[0].content_hash


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("KZT", "KZT"),
        ("тг", "KZT"),
        ("тенге", "KZT"),
        ("₸", "KZT"),
        ("398", "KZT"),
        ("руб.", "RUB"),
        ("usd", "USD"),
        (None, "KZT"),
        ("", "KZT"),
        ("у.е.", None),
    ],
)
def test_currency_normalization(raw, expected) -> None:
    assert normalize_currency(raw, "KZT") == expected


def test_unknown_currency_and_empty_documents_are_skipped() -> None:
    snapshot = OneCSnapshot()
    snapshot.documents["d1"] = OneCDocument(
        "d1",
        "1",
        DocumentKind.SALE,
        datetime(2026, 1, 1),
        "у.е.",
        None,
        (OneCDocumentLine("p", None, Decimal(1), Decimal(1)),),
    )
    snapshot.documents["d2"] = OneCDocument(
        "d2",
        "2",
        DocumentKind.SALE,
        datetime(2026, 1, 1),
        "KZT",
        None,
        (OneCDocumentLine("p", None, Decimal(-1), Decimal(1)),),
    )
    plan = plan_sync(snapshot, MappingOptions())
    assert plan.orders == [] and plan.skipped == 2
