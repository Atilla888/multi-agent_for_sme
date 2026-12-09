"""CommerceML 2 parsing: realistic 1C packages, change-only files and malformed input."""

import io
import zipfile
from datetime import datetime
from decimal import Decimal

import pytest

from platform_backend.integrations.onec.commerceml import read_package, read_paths, write_orders
from platform_backend.integrations.onec.models import DocumentKind, OneCError
from tests.onec_support import COMMERCEML, package_files, package_zip

NIKE = "c0ffee00-0000-4000-8000-000000000001"
NIKE_42 = f"{NIKE}#f00d0000-0000-4000-8000-000000000042"
MEGA = "e5e50000-0000-4000-8000-000000000001"
ALATAU = "e5e50000-0000-4000-8000-000000000002"


def test_package_files_parse_into_one_snapshot() -> None:
    snapshot = read_package(package_files())

    assert len(snapshot.products) == 6  # the Товар without Ид is skipped with a warning
    assert any("has no Ид" in warning for warning in snapshot.warnings)
    nike = snapshot.products[NIKE]
    assert nike.name == "Кроссовки Nike Air Max 90"
    assert (nike.article, nike.unit, nike.group) == (
        "AM90",
        "шт",
        "a1f00000-0000-4000-8000-000000000011",
    )
    assert snapshot.products["c0ffee00-0000-4000-8000-000000000004"].unit == "пар"
    assert snapshot.products["c0ffee00-0000-4000-8000-000000000005"].is_service
    assert snapshot.products["c0ffee00-0000-4000-8000-000000000006"].deleted

    assert snapshot.warehouses == {MEGA: "Магазин ТРЦ Mega Alma-Ata", ALATAU: "Склад Алатау"}
    assert snapshot.price_types["d1ce0000-0000-4000-8000-000000000001"] == ("Розничная", "KZT")

    offer = snapshot.offers[NIKE_42]
    assert offer.characteristics == (("Размер", "42"), ("Цвет", "белый"))
    assert dict(offer.stock_by_warehouse) == {MEGA: Decimal(3), ALATAU: Decimal(4)}
    assert offer.total_stock == Decimal(7)
    assert {price.amount for price in offer.prices} == {Decimal("45990.00"), Decimal("39000.00")}
    ultraboost = snapshot.offers[
        "c0ffee00-0000-4000-8000-000000000002#f00d0000-0000-4000-8000-000000000141"
    ]
    assert ultraboost.prices[0].amount == Decimal("62500.00")  # "62 500,00" in the file
    cream = snapshot.offers["c0ffee00-0000-4000-8000-000000000003"]
    assert (cream.prices[0].coefficient, cream.prices[0].currency) == (Decimal(2), "398")
    assert snapshot.only_changes is False


def test_order_documents_parse_with_buyer_and_lines() -> None:
    snapshot = read_package(package_files())

    order = snapshot.documents["0bde0000-0000-4000-8000-000000000001"]
    assert order.kind is DocumentKind.ORDER
    assert (order.number, order.date) == ("УТ-000123", datetime(2026, 11, 3, 14, 22, 10))
    assert order.counterparty_guid == "ca11e000-0000-4000-8000-000000000001"
    assert [line.quantity for line in order.lines] == [Decimal(1), Decimal(2), Decimal(1)]
    assert order.lines[2].is_service
    assert order.posted and not order.cancelled
    assert snapshot.counterparties[order.counterparty_guid].contact == "+7 701 555 12 34"

    assert snapshot.documents["0bde0000-0000-4000-8000-000000000002"].cancelled
    receipt = snapshot.documents["0bde0000-0000-4000-8000-000000000003"]
    assert receipt.kind is DocumentKind.SALE and receipt.counterparty_guid is None
    assert receipt.date == datetime(2026, 11, 15, 18, 40)
    returned = snapshot.documents["0bde0000-0000-4000-8000-000000000004"]
    assert returned.kind is DocumentKind.OTHER


def test_zip_package_equals_loose_files_and_ignores_images() -> None:
    from_zip = read_package([("import0_1.zip", package_zip())])
    loose = read_package(package_files())

    assert from_zip.products == loose.products
    assert from_zip.offers == loose.offers
    assert from_zip.documents == loose.documents


def test_directory_is_read_in_import_offers_orders_order(tmp_path) -> None:
    for name, data in reversed(package_files()):
        (tmp_path / name).write_bytes(data)
    snapshot = read_paths([tmp_path])
    assert len(snapshot.offers) == 5 and len(snapshot.documents) == 4


def test_change_only_offers_package_is_flagged() -> None:
    snapshot = read_package(
        [("offers_changes.xml", (COMMERCEML / "offers_changes.xml").read_bytes())]
    )
    assert snapshot.only_changes is True
    assert snapshot.products == {}
    assert snapshot.offers[NIKE_42].prices[0].amount == Decimal("47990.00")


def test_prices_and_rests_in_separate_files_are_merged() -> None:
    head = '<?xml version="1.0" encoding="UTF-8"?><КоммерческаяИнформация ВерсияСхемы="2.08">'
    prices = (
        head + "<ПакетПредложений><Предложения><Предложение><Ид>p1#c1</Ид><Цены><Цена>"
        "<ИдТипаЦены>t</ИдТипаЦены><ЦенаЗаЕдиницу>1500</ЦенаЗаЕдиницу>"
        "</Цена></Цены></Предложение></Предложения></ПакетПредложений></КоммерческаяИнформация>"
    )
    rests = (
        head + "<ПакетПредложений><Предложения><Предложение><Ид>p1#c1</Ид><Остатки><Остаток>"
        "<Склад><Ид>s1</Ид><Количество>4</Количество></Склад></Остаток><Остаток><Склад><Ид>s2</Ид>"
        "<Количество>1.5</Количество></Склад></Остаток></Остатки></Предложение></Предложения>"
        "</ПакетПредложений></КоммерческаяИнформация>"
    )
    snapshot = read_package([("prices_1.xml", prices.encode()), ("rests_1.xml", rests.encode())])
    offer = snapshot.offers["p1#c1"]
    assert offer.prices[0].amount == Decimal(1500)
    assert dict(offer.stock_by_warehouse) == {"s1": Decimal(4), "s2": Decimal("1.5")}


def test_windows_1251_file_is_decoded() -> None:
    text = (
        '<?xml version="1.0" encoding="windows-1251"?>'
        '<КоммерческаяИнформация ВерсияСхемы="2.04"><Каталог><Товары><Товар>'
        "<Ид>g1</Ид><Наименование>Сапоги зимние</Наименование></Товар></Товары></Каталог>"
        "</КоммерческаяИнформация>"
    )
    snapshot = read_package([("import.xml", text.encode("cp1251"))])
    assert snapshot.products["g1"].name == "Сапоги зимние"


def test_commerceml_3_container_documents_are_read() -> None:
    text = (
        '<КоммерческаяИнформация xmlns="urn:1C.ru:commerceml_3" ВерсияСхемы="3.1">'
        "<Контейнер><Документ><Ид>d1</Ид><Номер>1</Номер><Дата>2026-11-01</Дата>"
        "<ХозОперация>Заказ товара</ХозОперация><Товары><Товар><Ид>p1</Ид>"
        "<ЦенаЗаЕдиницу>10</ЦенаЗаЕдиницу><Количество>3</Количество></Товар></Товары>"
        "</Документ></Контейнер></КоммерческаяИнформация>"
    )
    snapshot = read_package([("orders.xml", text.encode())])
    assert snapshot.documents["d1"].lines[0].quantity == Decimal(3)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (
            (COMMERCEML / "import0_1.xml").read_bytes()[:1500],
            "import0_1.xml: malformed XML at line",
        ),
        (b'<?xml version="1.0"?><Catalog/>', "root element is not"),
        (b"PK\x03\x04 broken archive", "not a valid zip archive"),
        (b"name;price\nshoes;100\n", "not an XML document"),
        (
            "<КоммерческаяИнформация><Прочее/></КоммерческаяИнформация>".encode(),
            "no Каталог, ПакетПредложений or Документ",
        ),
    ],
)
def test_malformed_input_fails_with_safe_message(data: bytes, message: str) -> None:
    with pytest.raises(OneCError, match=message):
        read_package([("import0_1.xml", data)])


def test_one_bad_file_fails_the_whole_package() -> None:
    files = [*package_files(), ("offers_broken.xml", b"<?xml version='1.0'?><a><b></a>")]
    with pytest.raises(OneCError, match="offers_broken.xml"):
        read_package(files)


@pytest.mark.parametrize(
    "payload",
    [
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
        "<КоммерческаяИнформация>&e;</КоммерческаяИнформация>",
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]>'
        "<КоммерческаяИнформация>&b;</КоммерческаяИнформация>",
    ],
)
def test_entities_and_doctype_are_refused(payload: str) -> None:
    with pytest.raises(OneCError, match="DOCTYPE"):
        read_package([("import.xml", payload.encode())])


def test_zip_without_xml_is_rejected() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", "nothing here")
    with pytest.raises(OneCError, match="no XML files"):
        read_package([("package.zip", buffer.getvalue())])


def test_exported_orders_read_back_as_commerceml_documents() -> None:
    data = write_orders(
        [
            {
                "id": "9f0e0000-0000-4000-8000-000000000001",
                "number": "SME-9F0E0000",
                "created_local": datetime(2026, 12, 1, 15, 30, 5),
                "currency": "KZT",
                "total": "91980.00",
                "customer": {"id": "c-1", "name": "Ерлан <Тест> & Ко", "contact": "+7 700"},
                "lines": [
                    {
                        "id": NIKE_42,
                        "name": "Кроссовки Nike Air Max 90 (42, белый)",
                        "article": "AM90-42-белый",
                        "quantity": "2",
                        "unit_price": "45990.00",
                        "amount": "91980.00",
                    }
                ],
            }
        ],
        datetime(2026, 12, 1, 16, 0),
    )
    assert b'xmlns="urn:1C.ru:commerceml_2"' in data
    snapshot = read_package([("orders.xml", data)])
    document = snapshot.documents["9f0e0000-0000-4000-8000-000000000001"]
    assert document.kind is DocumentKind.ORDER
    assert document.date == datetime(2026, 12, 1, 15, 30, 5)
    assert document.lines[0].key == NIKE_42
    assert document.lines[0].quantity == Decimal(2)
    assert snapshot.counterparties["c-1"].name == "Ерлан <Тест> & Ко"
