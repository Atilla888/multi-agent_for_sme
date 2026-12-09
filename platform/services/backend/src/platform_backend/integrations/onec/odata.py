"""Reader for the 1C standard OData interface (``/odata/standard.odata/``).

The infobase must be published on a web server with "Публиковать стандартный интерфейс
OData" ticked, and the entity sets below added to the OData composition
(``УстановитьСоставСтандартногоИнтерфейсаOData`` or the BSP settings form). Entity and
field names differ between configurations and releases (``ЦеныНоменклатуры`` vs
``ЦеныНоменклатуры25``), so they live in an overridable :class:`ODataProfile` whose
defaults follow 1C:Управление торговлей 11. Check them against the base's ``$metadata``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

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
)

EMPTY_GUID = "00000000-0000-0000-0000-000000000000"
MAX_RESPONSE_BYTES = 50 * 1024 * 1024


class DocumentSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_set: str
    kind: DocumentKind = DocumentKind.SALE
    lines_field: str = "Товары"
    counterparty_field: str | None = "Контрагент_Key"
    currency_field: str | None = "Валюта_Key"
    product_field: str = "Номенклатура_Key"
    characteristic_field: str | None = "Характеристика_Key"
    quantity_field: str = "Количество"
    price_field: str = "Цена"
    amount_field: str = "Сумма"


class ODataProfile(BaseModel):
    """Entity sets and fields to read. Defaults: 1C:Управление торговлей 11."""

    model_config = ConfigDict(extra="forbid")

    products: str = "Catalog_Номенклатура"
    product_article_field: str = "Артикул"
    product_unit_field: str | None = "ЕдиницаИзмерения_Key"
    product_type_field: str | None = "ТипНоменклатуры"
    characteristics: str | None = "Catalog_ХарактеристикиНоменклатуры"
    units: str | None = "Catalog_УпаковкиЕдиницыИзмерения"
    warehouses: str = "Catalog_Склады"
    price_types: str = "Catalog_ВидыЦен"
    price_type_currency_field: str = "ВалютаЦены_Key"
    currencies: str = "Catalog_Валюты"
    prices: str = "InformationRegister_ЦеныНоменклатуры/SliceLast()"
    price_value_field: str = "Цена"
    price_type_field: str = "ВидЦены_Key"
    stock: str = "AccumulationRegister_ТоварыНаСкладах/Balance()"
    stock_quantity_field: str = "ВНаличииBalance"
    stock_warehouse_field: str = "Склад_Key"
    counterparties: str = "Catalog_Контрагенты"
    documents: list[DocumentSource] = Field(
        default_factory=lambda: [
            DocumentSource(entity_set="Document_РеализацияТоваровУслуг"),
            DocumentSource(entity_set="Document_ЗаказКлиента", kind=DocumentKind.ORDER),
        ]
    )


class ODataClient:
    """Pages through 1C entity sets with ``$top``/``$skip``; credentials never leave here."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: SecretStr,
        *,
        page_size: int = 500,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._root = base_url.rstrip("/") + "/odata/standard.odata/"
        self._page_size = page_size
        self._client = httpx.Client(
            auth=httpx.BasicAuth(username, password.get_secret_value()),
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ODataClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _get(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        url = self._root + quote(path, safe="/()=,'_")
        try:
            response = self._client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise OneCError(f"1C OData is unreachable ({type(exc).__name__})") from exc
        if response.status_code in {401, 403}:
            raise OneCError("1C OData rejected the credentials or the user lacks rights")
        if response.status_code == 404:
            raise OneCError(f"1C OData has no entity set {path}; check the OData composition")
        if response.status_code >= 400:
            raise OneCError(f"1C OData returned HTTP {response.status_code} for {path}")
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise OneCError(f"1C OData response for {path} is too large")
        try:
            body = response.json()
        except ValueError as exc:
            raise OneCError(f"1C OData returned non-JSON for {path}") from exc
        values = body.get("value") if isinstance(body, dict) else None
        if not isinstance(values, list):
            raise OneCError(f"1C OData response for {path} has no value list")
        return [item for item in values if isinstance(item, dict)]

    def entities(
        self, path: str, *, filter_expr: str | None = None, select: str | None = None
    ) -> Iterator[dict[str, Any]]:
        skip = 0
        while True:
            params = {"$format": "json", "$top": str(self._page_size), "$skip": str(skip)}
            if filter_expr:
                params["$filter"] = filter_expr
            if select:
                params["$select"] = select
            page = self._get(path, params)
            yield from page
            if len(page) < self._page_size:
                return
            skip += self._page_size


# --------------------------------------------------------------------------- snapshot


def _ref(value: object) -> str | None:
    text = str(value) if value else ""
    return text if text and text != EMPTY_GUID else None


def _num(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _str(value: object) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _date(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value)).replace(tzinfo=None)
    except ValueError:
        return None


def _currency_code(item: dict[str, Any]) -> str | None:
    # Catalog_Валюты: Code is the numeric ISO code (398), Description the short name (KZT/тенге)
    return _str(item.get("Description")) or _str(item.get("Code"))


def read_odata(
    client: ODataClient,
    profile: ODataProfile,
    *,
    price_type_name: str | None = None,
    documents_since: date | None = None,
    include_documents: bool = True,
) -> OneCSnapshot:
    snapshot = OneCSnapshot()

    units: dict[str, str] = {}
    if profile.units:
        for item in client.entities(profile.units, select="Ref_Key,Description"):
            if ref := _ref(item.get("Ref_Key")):
                units[ref] = _str(item.get("Description")) or ""

    for item in client.entities(profile.products):
        guid = _ref(item.get("Ref_Key"))
        if guid is None or item.get("IsFolder"):
            continue
        name = _str(item.get("Description"))
        if not name:
            snapshot.skip(f"{profile.products} {guid} has no Description; skipped")
            continue
        product_type = _str(item.get(profile.product_type_field or "")) or ""
        snapshot.products[guid] = OneCProduct(
            guid=guid,
            name=name,
            article=_str(item.get(profile.product_article_field)),
            code=_str(item.get("Code")),
            unit=units.get(_ref(item.get(profile.product_unit_field or "")) or ""),
            group=_ref(item.get("Parent_Key")),
            deleted=bool(item.get("DeletionMark")),
            is_service=product_type.lower() in {"услуга", "service"},
            data_version=_str(item.get("DataVersion")),
        )

    characteristic_names: dict[str, str] = {}
    if profile.characteristics:
        for item in client.entities(profile.characteristics, select="Ref_Key,Description"):
            if ref := _ref(item.get("Ref_Key")):
                characteristic_names[ref] = _str(item.get("Description")) or ref

    for item in client.entities(profile.warehouses, select="Ref_Key,Description"):
        if ref := _ref(item.get("Ref_Key")):
            snapshot.warehouses[ref] = _str(item.get("Description")) or ref

    currencies = {
        ref: _currency_code(item)
        for item in client.entities(profile.currencies)
        if (ref := _ref(item.get("Ref_Key")))
    }
    for item in client.entities(profile.price_types):
        if ref := _ref(item.get("Ref_Key")):
            currency_ref = _ref(item.get(profile.price_type_currency_field))
            snapshot.price_types[ref] = (
                _str(item.get("Description")) or ref,
                currencies.get(currency_ref or ""),
            )

    wanted_type: str | None = None
    if price_type_name:
        wanted = price_type_name.strip().lower()
        wanted_type = next(
            (ref for ref, (name, _) in snapshot.price_types.items() if name.lower() == wanted),
            None,
        )
        if wanted_type is None:
            raise OneCError(f"Price type {price_type_name!r} is not in {profile.price_types}")

    def variant(
        item: dict[str, Any], product_field: str, char_field: str | None
    ) -> tuple[str | None, str | None]:
        return _ref(item.get(product_field)), _ref(item.get(char_field or ""))

    for item in client.entities(profile.prices):
        product, characteristic = variant(item, "Номенклатура_Key", "Характеристика_Key")
        price_type = _ref(item.get(profile.price_type_field))
        amount = _num(item.get(profile.price_value_field))
        if product is None or amount is None:
            continue
        if wanted_type is not None and price_type != wanted_type:
            continue
        currency = snapshot.price_types.get(price_type or "", ("", None))[1]
        snapshot.merge_offer(
            OneCOffer(
                product_guid=product,
                characteristic_guid=characteristic,
                prices=(OfferPrice(price_type, amount, currency),),
            )
        )

    stock: dict[tuple[str, str | None], dict[str, Decimal]] = {}
    for item in client.entities(profile.stock):
        product, characteristic = variant(item, "Номенклатура_Key", "Характеристика_Key")
        quantity = _num(item.get(profile.stock_quantity_field))
        warehouse = _ref(item.get(profile.stock_warehouse_field)) or "-"
        if product is None or quantity is None:
            continue
        per_store = stock.setdefault((product, characteristic), {})
        per_store[warehouse] = per_store.get(warehouse, Decimal(0)) + quantity
    for (product, characteristic), per_store in stock.items():
        snapshot.merge_offer(
            OneCOffer(
                product_guid=product,
                characteristic_guid=characteristic,
                stock_by_warehouse=tuple(per_store.items()),
            )
        )

    # Give variants their characteristic name ("42, белый") as a readable suffix.
    for key, offer in list(snapshot.offers.items()):
        if offer.characteristic_guid and not offer.characteristics:
            label = characteristic_names.get(offer.characteristic_guid)
            if label:
                snapshot.offers[key] = OneCOffer(
                    product_guid=offer.product_guid,
                    characteristic_guid=offer.characteristic_guid,
                    name=offer.name,
                    article=offer.article,
                    characteristics=(("Характеристика", label),),
                    prices=offer.prices,
                    stock_by_warehouse=offer.stock_by_warehouse,
                    total_stock=offer.total_stock,
                    unit=offer.unit,
                )

    referenced_parties: set[str] = set()
    for source in profile.documents if include_documents else []:
        date_filter = (
            f"Date ge datetime'{documents_since.isoformat()}T00:00:00'" if documents_since else None
        )
        for item in client.entities(source.entity_set, filter_expr=date_filter):
            document = _document(item, source, currencies, snapshot)
            if document is None:
                continue
            snapshot.documents[document.guid] = document
            if document.counterparty_guid:
                referenced_parties.add(document.counterparty_guid)

    if referenced_parties:
        for item in client.entities(profile.counterparties):
            ref = _ref(item.get("Ref_Key"))
            if ref is None or ref not in referenced_parties or item.get("IsFolder"):
                continue
            contacts = item.get("КонтактнаяИнформация")
            contact = None
            if isinstance(contacts, list):
                contact = next(
                    (_str(c.get("Представление")) for c in contacts if isinstance(c, dict)), None
                )
            snapshot.counterparties[ref] = OneCCounterparty(
                guid=ref,
                name=_str(item.get("Description")) or ref,
                full_name=_str(item.get("НаименованиеПолное")),
                contact=contact,
                deleted=bool(item.get("DeletionMark")),
                data_version=_str(item.get("DataVersion")),
            )
    return snapshot


def _document(
    item: dict[str, Any],
    source: DocumentSource,
    currencies: dict[str, str | None],
    snapshot: OneCSnapshot,
) -> OneCDocument | None:
    guid = _ref(item.get("Ref_Key"))
    moment = _date(item.get("Date"))
    if guid is None or moment is None:
        snapshot.skip(f"{source.entity_set}: a document without Ref_Key or Date was skipped")
        return None
    raw_lines = item.get(source.lines_field)
    if not isinstance(raw_lines, list):
        snapshot.skip(f"{source.entity_set} {guid}: no {source.lines_field} table; skipped")
        return None
    lines = []
    for line in raw_lines:
        if not isinstance(line, dict):
            continue
        product = _ref(line.get(source.product_field))
        quantity = _num(line.get(source.quantity_field))
        price = _num(line.get(source.price_field))
        amount = _num(line.get(source.amount_field))
        if price is None and amount is not None and quantity:
            price = amount / quantity
        if product is None or quantity is None or price is None:
            snapshot.skip(f"{source.entity_set} {guid}: an incomplete line was skipped")
            continue
        lines.append(
            OneCDocumentLine(
                product_guid=product,
                characteristic_guid=_ref(line.get(source.characteristic_field or "")),
                quantity=quantity,
                unit_price=price,
            )
        )
    currency_ref = _ref(item.get(source.currency_field or ""))
    return OneCDocument(
        guid=guid,
        number=_str(item.get("Number")),
        kind=source.kind,
        date=moment,
        currency=currencies.get(currency_ref or "") if currency_ref else None,
        counterparty_guid=_ref(item.get(source.counterparty_field or "")),
        lines=tuple(lines),
        posted=bool(item.get("Posted")),
        deleted=bool(item.get("DeletionMark")),
        data_version=_str(item.get("DataVersion")),
    )
