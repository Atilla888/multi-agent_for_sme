"""Transport-neutral view of what a 1C base exports.

CommerceML files and OData entity sets are both parsed into these values, so the
mapping and the sync never depend on where the data came from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class DocumentKind(StrEnum):
    ORDER = "ORDER"  # Заказ товара / ЗаказКлиента
    SALE = "SALE"  # Отпуск товара / РеализацияТоваровУслуг / ЧекККМ
    OTHER = "OTHER"  # returns, payments and the like: not imported


class OneCError(ValueError):
    """A package or response that cannot be imported at all; the message is safe to show."""


def offer_key(product_guid: str, characteristic_guid: str | None) -> str:
    """CommerceML offer id: ``product`` or ``product#characteristic``."""
    return f"{product_guid}#{characteristic_guid}" if characteristic_guid else product_guid


def split_offer_key(value: str) -> tuple[str, str | None]:
    product, _, characteristic = value.partition("#")
    return product, characteristic or None


@dataclass(frozen=True)
class OneCProduct:
    """Номенклатура: a catalogue item, before characteristics (size, colour) are applied."""

    guid: str
    name: str
    article: str | None = None
    code: str | None = None
    unit: str | None = None
    group: str | None = None
    deleted: bool = False
    is_service: bool = False
    data_version: str | None = None


@dataclass(frozen=True)
class OfferPrice:
    price_type_id: str | None
    amount: Decimal
    currency: str | None
    coefficient: Decimal = Decimal(1)


@dataclass(frozen=True)
class OneCOffer:
    """A sellable variant: a product, optionally with one characteristic."""

    product_guid: str
    characteristic_guid: str | None = None
    name: str | None = None
    article: str | None = None
    characteristics: tuple[tuple[str, str], ...] = ()
    prices: tuple[OfferPrice, ...] = ()
    stock_by_warehouse: tuple[tuple[str, Decimal], ...] = ()
    total_stock: Decimal | None = None
    unit: str | None = None

    @property
    def key(self) -> str:
        return offer_key(self.product_guid, self.characteristic_guid)


@dataclass(frozen=True)
class OneCCounterparty:
    """Контрагент."""

    guid: str
    name: str
    full_name: str | None = None
    contact: str | None = None
    deleted: bool = False
    data_version: str | None = None


@dataclass(frozen=True)
class OneCDocumentLine:
    product_guid: str
    characteristic_guid: str | None
    quantity: Decimal
    unit_price: Decimal
    name: str | None = None
    article: str | None = None
    is_service: bool = False

    @property
    def key(self) -> str:
        return offer_key(self.product_guid, self.characteristic_guid)


@dataclass(frozen=True)
class OneCDocument:
    """A sales-side document: customer order, shipment or retail receipt."""

    guid: str
    number: str | None
    kind: DocumentKind
    date: datetime  # local time of the 1C base, no tzinfo
    currency: str | None
    counterparty_guid: str | None
    lines: tuple[OneCDocumentLine, ...]
    posted: bool = True
    deleted: bool = False
    cancelled: bool = False
    status_text: str | None = None
    data_version: str | None = None


@dataclass
class OneCSnapshot:
    """Everything one import run read, merged across files or entity sets."""

    products: dict[str, OneCProduct] = field(default_factory=dict)
    offers: dict[str, OneCOffer] = field(default_factory=dict)
    counterparties: dict[str, OneCCounterparty] = field(default_factory=dict)
    documents: dict[str, OneCDocument] = field(default_factory=dict)
    warehouses: dict[str, str] = field(default_factory=dict)
    price_types: dict[str, tuple[str, str | None]] = field(default_factory=dict)  # id -> name, cur
    only_changes: bool = False
    warnings: list[str] = field(default_factory=list)
    skipped: int = 0  # source records that could not be read at all

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def skip(self, message: str) -> None:
        self.skipped += 1
        self.warnings.append(message)

    def merge_offer(self, offer: OneCOffer) -> None:
        """Prices and rests may arrive in separate files; combine them per offer id."""
        existing = self.offers.get(offer.key)
        if existing is None:
            self.offers[offer.key] = offer
            return
        stock = dict(existing.stock_by_warehouse)
        stock.update(dict(offer.stock_by_warehouse))
        prices = {price.price_type_id: price for price in existing.prices}
        prices.update({price.price_type_id: price for price in offer.prices})
        self.offers[offer.key] = OneCOffer(
            product_guid=existing.product_guid,
            characteristic_guid=existing.characteristic_guid,
            name=offer.name or existing.name,
            article=offer.article or existing.article,
            characteristics=offer.characteristics or existing.characteristics,
            prices=tuple(prices.values()),
            stock_by_warehouse=tuple(stock.items()),
            total_stock=(
                offer.total_stock if offer.total_stock is not None else existing.total_stock
            ),
            unit=offer.unit or existing.unit,
        )

    @property
    def is_empty(self) -> bool:
        return not (self.products or self.offers or self.counterparties or self.documents)
