"""CommerceML 2 reader and writer (the format of 1C's standard "Обмен с сайтом").

Reads ``import*.xml`` (Классификатор + Каталог), ``offers*.xml`` / ``prices*.xml`` /
``rests*.xml`` (ПакетПредложений) and order documents (Документ), on their own or
inside the ``.zip`` package 1C uploads. Files are identified by content, not name.

Safety: DOCTYPE and entity declarations are refused (no XXE, no entity expansion),
and package and file sizes are capped before parsing.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable, Iterator
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET  # noqa: N817  # only used as a tree builder
from xml.parsers import expat
from xml.sax.saxutils import escape

from platform_backend.integrations.onec.models import (
    DocumentKind,
    OfferPrice,
    OneCCounterparty,
    OneCDocument,
    OneCDocumentLine,
    OneCError,
    OneCOffer,
    OneCProduct,
    OneCSnapshot,
    split_offer_key,
)

MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_PACKAGE_BYTES = 512 * 1024 * 1024
MAX_ZIP_MEMBERS = 2_000
SCHEMA_VERSION = "2.08"
NAMESPACE = "urn:1C.ru:commerceml_2"

_TRUE = {"true", "истина", "да", "1", "yes"}


# --------------------------------------------------------------------------- XML basics


def _forbid(*_args: object) -> int:
    raise OneCError("DOCTYPE and entity declarations are not allowed in CommerceML")


def _local(tag: str) -> str:
    return tag.rsplit(":", 1)[-1]


def parse_xml(data: bytes, name: str) -> ET.Element:
    """Parse one XML document with entity expansion refused and namespaces stripped."""
    if len(data) > MAX_FILE_BYTES:
        raise OneCError(f"{name}: file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
    head = data[:4096].lstrip(b"\xef\xbb\xbf\r\n\t ")
    if not head.startswith(b"<"):
        raise OneCError(f"{name}: not an XML document")
    builder = ET.TreeBuilder()
    parser = expat.ParserCreate()  # no namespace processing: prefixes are stripped below
    parser.StartDoctypeDeclHandler = _forbid
    parser.EntityDeclHandler = _forbid
    parser.UnparsedEntityDeclHandler = _forbid
    parser.ExternalEntityRefHandler = _forbid
    parser.StartElementHandler = lambda tag, attrs: builder.start(_local(tag), attrs)
    parser.EndElementHandler = lambda tag: builder.end(_local(tag))
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(data, True)
        root = builder.close()
    except expat.ExpatError as exc:
        raise OneCError(f"{name}: malformed XML at line {exc.lineno}, column {exc.offset}") from exc
    if root.tag != "КоммерческаяИнформация":
        raise OneCError(f"{name}: root element is not КоммерческаяИнформация")
    return root


def _text(element: ET.Element | None, path: str | None = None) -> str | None:
    target = element.find(path) if element is not None and path else element
    if target is None or target.text is None:
        return None
    value = " ".join(target.text.split())
    return value or None


def _decimal(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    cleaned = raw.replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _bool(raw: str | None) -> bool:
    return raw is not None and raw.strip().lower() in _TRUE


def _requisites(element: ET.Element) -> dict[str, str]:
    """ЗначенияРеквизитов/ЗначениеРеквизита (Наименование, Значение) as a dict."""
    values: dict[str, str] = {}
    for item in element.findall("ЗначенияРеквизитов/ЗначениеРеквизита"):
        key, value = _text(item, "Наименование"), _text(item, "Значение")
        if key:
            values[key.lower()] = value or ""
    return values


def _characteristics(element: ET.Element) -> tuple[tuple[str, str], ...]:
    pairs = []
    for item in element.findall("ХарактеристикиТовара/ХарактеристикаТовара"):
        key, value = _text(item, "Наименование"), _text(item, "Значение")
        if key and value:
            pairs.append((key, value))
    return tuple(pairs)


def _unit(element: ET.Element) -> str | None:
    unit = element.find("БазоваяЕдиница")
    if unit is None:
        return None
    return _text(unit) or unit.get("НаименованиеКраткое") or unit.get("НаименованиеПолное")


def _is_deleted(element: ET.Element) -> bool:
    status = (element.get("Статус") or _text(element, "Статус") or "").lower()
    return status == "удален" or _bool(element.get("ПометкаУдаления"))


def _is_service(requisites: dict[str, str]) -> bool:
    kind = requisites.get("типноменклатуры") or requisites.get("видноменклатуры") or ""
    return kind.strip().lower() == "услуга"


# --------------------------------------------------------------------------- readers


def read_catalog(root: ET.Element, snapshot: OneCSnapshot, name: str) -> None:
    catalog = root.find("Каталог")
    if catalog is None:
        return
    if _bool(catalog.get("СодержитТолькоИзменения")) or _bool(
        _text(catalog, "СодержитТолькоИзменения")
    ):
        snapshot.only_changes = True
    for index, item in enumerate(catalog.findall("Товары/Товар"), start=1):
        guid_raw = _text(item, "Ид")
        product_name = _text(item, "Наименование")
        if not guid_raw or not product_name:
            snapshot.skip(f"{name}: Товар #{index} has no Ид or Наименование; skipped")
            continue
        guid, characteristic = split_offer_key(guid_raw)
        requisites = _requisites(item)
        product = OneCProduct(
            guid=guid,
            name=product_name,
            article=_text(item, "Артикул"),
            code=requisites.get("код") or _text(item, "Код"),
            unit=_unit(item),
            group=_text(item, "Группы/Ид"),
            deleted=_is_deleted(item),
            is_service=_is_service(requisites),
        )
        snapshot.products.setdefault(guid, product)
        if characteristic:
            # Some exports list each variant as its own Товар with Ид "product#char".
            snapshot.merge_offer(
                OneCOffer(
                    product_guid=guid,
                    characteristic_guid=characteristic,
                    name=product_name,
                    article=product.article,
                    characteristics=_characteristics(item),
                    unit=product.unit,
                )
            )


def _offer_stock(item: ET.Element) -> tuple[tuple[tuple[str, Decimal], ...], Decimal | None]:
    stock: dict[str, Decimal] = {}
    # CommerceML 2.x: <Склад ИдСклада=".." КоличествоНаСкладе=".."/>
    for store in item.findall("Склад"):
        warehouse, quantity = store.get("ИдСклада"), _decimal(store.get("КоличествоНаСкладе"))
        if warehouse and quantity is not None:
            stock[warehouse] = stock.get(warehouse, Decimal(0)) + quantity
    # CommerceML 3.x: <Остатки><Остаток><Склад><Ид/><Количество/></Склад></Остаток></Остатки>
    total: Decimal | None = None
    for rest in item.findall("Остатки/Остаток"):
        store_element = rest.find("Склад")
        if store_element is not None:
            warehouse = _text(store_element, "Ид")
            quantity = _decimal(_text(store_element, "Количество"))
            if warehouse and quantity is not None:
                stock[warehouse] = stock.get(warehouse, Decimal(0)) + quantity
        else:
            quantity = _decimal(_text(rest, "Количество"))
            if quantity is not None:
                total = (total or Decimal(0)) + quantity
    plain = _decimal(_text(item, "Количество"))
    return tuple(stock.items()), plain if plain is not None else total


def read_offers(root: ET.Element, snapshot: OneCSnapshot, name: str) -> None:
    for package in (root.find("ПакетПредложений"), root.find("ИзмененияПакетаПредложений")):
        if package is not None:
            _read_offer_package(package, snapshot, name)


def _read_offer_package(package: ET.Element, snapshot: OneCSnapshot, name: str) -> None:
    if _bool(package.get("СодержитТолькоИзменения")) or _bool(
        _text(package, "СодержитТолькоИзменения")
    ):
        snapshot.only_changes = True
    for price_type in package.findall("ТипыЦен/ТипЦены"):
        type_id = _text(price_type, "Ид")
        if type_id:
            snapshot.price_types[type_id] = (
                _text(price_type, "Наименование") or type_id,
                _text(price_type, "Валюта"),
            )
    for store in package.findall("Склады/Склад"):
        store_id = _text(store, "Ид")
        if store_id:
            snapshot.warehouses[store_id] = _text(store, "Наименование") or store_id
    for index, item in enumerate(package.findall("Предложения/Предложение"), start=1):
        raw_id = _text(item, "Ид")
        if not raw_id:
            snapshot.skip(f"{name}: Предложение #{index} has no Ид; skipped")
            continue
        product_guid, characteristic = split_offer_key(raw_id)
        prices = []
        for price in item.findall("Цены/Цена"):
            amount = _decimal(_text(price, "ЦенаЗаЕдиницу"))
            if amount is None:
                snapshot.warn(f"{name}: Предложение {raw_id} has an unreadable price; ignored")
                continue
            prices.append(
                OfferPrice(
                    price_type_id=_text(price, "ИдТипаЦены"),
                    amount=amount,
                    currency=_text(price, "Валюта"),
                    coefficient=_decimal(_text(price, "Коэффициент")) or Decimal(1),
                )
            )
        stock, total = _offer_stock(item)
        snapshot.merge_offer(
            OneCOffer(
                product_guid=product_guid,
                characteristic_guid=characteristic,
                name=_text(item, "Наименование"),
                article=_text(item, "Артикул"),
                characteristics=_characteristics(item),
                prices=tuple(prices),
                stock_by_warehouse=stock,
                total_stock=total,
                unit=_unit(item),
            )
        )


_KINDS = {
    "заказ товара": DocumentKind.ORDER,
    "отпуск товара": DocumentKind.SALE,
    "реализация": DocumentKind.SALE,
    "продажа": DocumentKind.SALE,
}


def _document_date(item: ET.Element) -> datetime | None:
    date_raw, time_raw = _text(item, "Дата"), _text(item, "Время")
    if not date_raw:
        return None
    try:
        if "T" in date_raw:
            return datetime.fromisoformat(date_raw).replace(tzinfo=None)
        moment = f"{date_raw}T{time_raw}" if time_raw else f"{date_raw}T00:00:00"
        return datetime.fromisoformat(moment).replace(tzinfo=None)
    except ValueError:
        return None


def _contact(party: ET.Element) -> str | None:
    for path in ("Контакты/Контакт", "КонтактнаяИнформация/Контакт"):
        for contact in party.findall(path):
            value = _text(contact, "Значение")
            if value:
                return value
    return _text(party, "Адрес/Представление")


def read_documents(root: ET.Element, snapshot: OneCSnapshot, name: str) -> None:
    # CommerceML 3.x wraps each document in a Контейнер.
    documents = root.findall("Документ") + root.findall("Контейнер/Документ")
    for index, item in enumerate(documents, start=1):
        guid = _text(item, "Ид")
        date = _document_date(item)
        if not guid or date is None:
            snapshot.skip(f"{name}: Документ #{index} has no Ид or a readable Дата; skipped")
            continue
        operation = (_text(item, "ХозОперация") or "").lower()
        kind = _KINDS.get(operation, DocumentKind.OTHER)
        buyer_guid = None
        for party in item.findall("Контрагенты/Контрагент"):
            role = (_text(party, "Роль") or "покупатель").lower()
            party_guid = _text(party, "Ид")
            party_name = _text(party, "Наименование") or _text(party, "ПолноеНаименование")
            if role != "покупатель" or not party_guid or not party_name:
                continue
            buyer_guid = party_guid
            snapshot.counterparties[party_guid] = OneCCounterparty(
                guid=party_guid,
                name=party_name,
                full_name=_text(party, "ПолноеНаименование"),
                contact=_contact(party),
            )
        lines = []
        for position, line in enumerate(item.findall("Товары/Товар"), start=1):
            line_id = _text(line, "Ид")
            quantity = _decimal(_text(line, "Количество"))
            price = _decimal(_text(line, "ЦенаЗаЕдиницу"))
            total = _decimal(_text(line, "Сумма"))
            if price is None and total is not None and quantity:
                price = total / quantity
            if not line_id or quantity is None or price is None:
                snapshot.skip(f"{name}: Документ {guid} line {position} is incomplete; skipped")
                continue
            product_guid, characteristic = split_offer_key(line_id)
            lines.append(
                OneCDocumentLine(
                    product_guid=product_guid,
                    characteristic_guid=characteristic,
                    quantity=quantity,
                    unit_price=price,
                    name=_text(line, "Наименование"),
                    article=_text(line, "Артикул"),
                    is_service=_is_service(_requisites(line)),
                )
            )
        requisites = _requisites(item)
        snapshot.documents[guid] = OneCDocument(
            guid=guid,
            number=_text(item, "Номер"),
            kind=kind,
            date=date,
            currency=_text(item, "Валюта"),
            counterparty_guid=buyer_guid,
            lines=tuple(lines),
            posted=_bool(requisites.get("проведен", "true")),
            deleted=_bool(requisites.get("пометкаудаления")),
            cancelled=_bool(requisites.get("отменен")),
            status_text=requisites.get("статус заказа") or requisites.get("статус"),
        )


def read_document(data: bytes, name: str, snapshot: OneCSnapshot) -> None:
    root = parse_xml(data, name)
    known = {
        "Классификатор",
        "Каталог",
        "ПакетПредложений",
        "ИзмененияПакетаПредложений",
        "Документ",
        "Контейнер",
    }
    if not any(child.tag in known for child in root):
        raise OneCError(f"{name}: no Каталог, ПакетПредложений or Документ found")
    read_catalog(root, snapshot, name)
    read_offers(root, snapshot, name)
    read_documents(root, snapshot, name)


# --------------------------------------------------------------------------- packages


def _ordered(names: Iterable[str]) -> list[str]:
    """import before offers before orders, so products exist before their offers."""

    def rank(member: str) -> tuple[int, str]:
        base = Path(member).name.lower()
        order = 0 if base.startswith("import") else 2 if base.startswith("order") else 1
        return order, base

    return sorted(names, key=rank)


def _zip_members(data: bytes, name: str) -> Iterator[tuple[str, bytes]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise OneCError(f"{name}: not a valid zip archive") from exc
    with archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > MAX_ZIP_MEMBERS:
            raise OneCError(f"{name}: archive has too many files")
        if sum(info.file_size for info in infos) > MAX_PACKAGE_BYTES:
            raise OneCError(f"{name}: archive expands beyond the size limit")
        xml_names = _ordered(i.filename for i in infos if i.filename.lower().endswith(".xml"))
        if not xml_names:
            raise OneCError(f"{name}: archive contains no XML files")
        for member in xml_names:
            info = archive.getinfo(member)
            if info.file_size > MAX_FILE_BYTES:
                raise OneCError(f"{name}/{member}: file is larger than the limit")
            yield f"{name}/{member}", archive.read(member)


def read_package(files: Iterable[tuple[str, bytes]]) -> OneCSnapshot:
    """Parse a set of CommerceML files (XML or zip). Any malformed file fails the whole set,
    before anything is written, so a broken upload never half-applies."""
    snapshot = OneCSnapshot()
    expanded: list[tuple[str, bytes]] = []
    for name, data in files:
        if data[:4] == b"PK\x03\x04":
            expanded.extend(_zip_members(data, name))
        else:
            expanded.append((name, data))
    if not expanded:
        raise OneCError("No CommerceML files were supplied")
    by_name = dict(expanded)
    for name in _ordered(by_name):
        read_document(by_name[name], name, snapshot)
    return snapshot


def read_paths(paths: Iterable[Path]) -> OneCSnapshot:
    files: list[tuple[str, bytes]] = []
    for path in paths:
        candidates = sorted(path.rglob("*")) if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.is_file() and candidate.suffix.lower() in {".xml", ".zip"}:
                if candidate.stat().st_size > MAX_PACKAGE_BYTES:
                    raise OneCError(f"{candidate.name}: file is larger than the limit")
                files.append((candidate.name, candidate.read_bytes()))
    return read_package(files)


# --------------------------------------------------------------------------- writer


def _element(tag: str, value: object | None) -> str:
    return "" if value is None or value == "" else f"<{tag}>{escape(str(value))}</{tag}>"


def write_orders(orders: Iterable[dict[str, Any]], generated_at: datetime) -> bytes:
    """Render platform orders as a CommerceML 2 document package for 1C to load.

    Each order dict carries: id, number, created_local (naive datetime), currency, total,
    customer {id, name, contact}, lines [{id, name, article, quantity, unit_price, amount}].
    """
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<КоммерческаяИнформация xmlns="{NAMESPACE}" ВерсияСхемы="{SCHEMA_VERSION}" '
        f'ДатаФормирования="{generated_at.replace(microsecond=0).isoformat()}">',
    ]
    for order in orders:
        moment: datetime = order["created_local"]
        customer = order["customer"]
        parts.append("<Документ>")
        parts.append(_element("Ид", order["id"]))
        parts.append(_element("Номер", order["number"]))
        parts.append(_element("Дата", moment.date().isoformat()))
        parts.append(_element("Время", moment.time().replace(microsecond=0).isoformat()))
        parts.append(_element("ХозОперация", "Заказ товара"))
        parts.append(_element("Роль", "Продавец"))
        parts.append(_element("Валюта", order["currency"]))
        parts.append(_element("Курс", "1"))
        parts.append(_element("Сумма", order["total"]))
        parts.append("<Контрагенты><Контрагент>")
        parts.append(_element("Ид", customer["id"]))
        parts.append(_element("Наименование", customer["name"]))
        parts.append(_element("ПолноеНаименование", customer["name"]))
        parts.append(_element("Роль", "Покупатель"))
        if customer.get("contact"):
            parts.append("<Контакты><Контакт>")
            parts.append(_element("Тип", "Прочее"))
            parts.append(_element("Значение", customer["contact"]))
            parts.append("</Контакт></Контакты>")
        parts.append("</Контрагент></Контрагенты>")
        parts.append("<Товары>")
        for line in order["lines"]:
            parts.append("<Товар>")
            parts.append(_element("Ид", line["id"]))
            parts.append(_element("Артикул", line.get("article")))
            parts.append(_element("Наименование", line["name"]))
            parts.append(
                '<БазоваяЕдиница Код="796" НаименованиеПолное="Штука" '
                'МеждународноеСокращение="PCE">шт</БазоваяЕдиница>'
            )
            parts.append(_element("ЦенаЗаЕдиницу", line["unit_price"]))
            parts.append(_element("Количество", line["quantity"]))
            parts.append(_element("Сумма", line["amount"]))
            parts.append(
                "<ЗначенияРеквизитов>"
                "<ЗначениеРеквизита><Наименование>ВидНоменклатуры</Наименование>"
                "<Значение>Товар</Значение></ЗначениеРеквизита>"
                "<ЗначениеРеквизита><Наименование>ТипНоменклатуры</Наименование>"
                "<Значение>Товар</Значение></ЗначениеРеквизита>"
                "</ЗначенияРеквизитов>"
            )
            parts.append("</Товар>")
        parts.append("</Товары>")
        parts.append(
            "<ЗначенияРеквизитов>"
            "<ЗначениеРеквизита><Наименование>Статус заказа</Наименование>"
            "<Значение>Подтвержден</Значение></ЗначениеРеквизита>"
            "<ЗначениеРеквизита><Наименование>Источник</Наименование>"
            "<Значение>SME platform</Значение></ЗначениеРеквизита>"
            "</ЗначенияРеквизитов>"
        )
        parts.append("</Документ>")
    parts.append("</КоммерческаяИнформация>")
    return "".join(parts).encode("utf-8")
