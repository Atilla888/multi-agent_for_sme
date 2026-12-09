"""Pure mapping from a 1C snapshot onto platform records. No I/O, fully unit-testable.

Platform model vs 1C:
* one platform product per sellable variant (1C product, or product + characteristic),
  because platform products carry their own price and stock and have no variant table;
* inventory is one row per product, so 1C stock is summed over the selected warehouses;
* every 1C document becomes an order; posted shipments/receipts/orders are CONFIRMED and
  therefore count in sales reports, unposted ones stay CREATED, and deleted or cancelled
  ones become NEEDS_ATTENTION (excluded from sales);
* retail receipts without a buyer go to one "Розничный покупатель (1С)" customer.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from platform_backend.domain.models import OrderStatus
from platform_backend.integrations.onec.models import (
    DocumentKind,
    OneCCounterparty,
    OneCOffer,
    OneCProduct,
    OneCSnapshot,
    offer_key,
)

RETAIL_CUSTOMER_KEY = "__retail__"
RETAIL_CUSTOMER_NAME = "Розничный покупатель (1С)"
FOUR_PLACES = Decimal("0.0001")
MAX_AMOUNT = Decimal("100000000000000")

_CURRENCIES = {
    "kzt": "KZT",
    "398": "KZT",
    "тг": "KZT",
    "тг.": "KZT",
    "тенге": "KZT",
    "₸": "KZT",
    "rub": "RUB",
    "643": "RUB",
    "руб": "RUB",
    "руб.": "RUB",
    "рубль": "RUB",
    "usd": "USD",
    "840": "USD",
    "eur": "EUR",
    "978": "EUR",
    "kgs": "KGS",
    "417": "KGS",
    "uzs": "UZS",
    "860": "UZS",
    "cny": "CNY",
    "156": "CNY",
}


def normalize_currency(raw: str | None, default: str) -> str | None:
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _CURRENCIES:
        return _CURRENCIES[value]
    if len(value) == 3 and value.isascii() and value.isalpha():
        return value.upper()
    return None


def _q(value: Decimal) -> Decimal:
    return value.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def fingerprint(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MappingOptions:
    default_currency: str = "KZT"
    price_type: str | None = None  # id or name; default: "Розничная", else the first type
    warehouses: tuple[str, ...] = ()  # ids or names; empty = all warehouses
    import_documents: bool = True


@dataclass(frozen=True)
class PlannedProduct:
    key: str  # offer key: product GUID or "product#characteristic"
    sku: str
    name: str
    price: Decimal | None  # None: keep the current price (a change-only package)
    currency: str | None
    active: bool | None  # None: keep the current flag (no price in a change-only package)
    unit: str | None
    auto_created: bool = False

    @property
    def content_hash(self) -> str:
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class PlannedStock:
    key: str
    quantity: Decimal

    @property
    def content_hash(self) -> str:
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class PlannedCustomer:
    key: str
    display_name: str
    contact_reference: str | None

    @property
    def content_hash(self) -> str:
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class PlannedLine:
    product_key: str
    quantity: Decimal
    unit_price: Decimal


@dataclass(frozen=True)
class PlannedOrder:
    key: str
    number: str | None
    status: OrderStatus
    local_time: datetime
    currency: str
    customer_key: str
    lines: tuple[PlannedLine, ...]

    @property
    def content_hash(self) -> str:
        return fingerprint(asdict(self))


@dataclass
class SyncPlan:
    products: list[PlannedProduct] = field(default_factory=list)
    stock: list[PlannedStock] = field(default_factory=list)
    customers: list[PlannedCustomer] = field(default_factory=list)
    orders: list[PlannedOrder] = field(default_factory=list)
    skipped: int = 0
    warnings: list[str] = field(default_factory=list)

    def skip(self, message: str) -> None:
        self.skipped += 1
        self.warnings.append(message)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split())
    return text or None


def _variant_suffix(offer: OneCOffer) -> str | None:
    values = [value for _, value in offer.characteristics if value]
    if values:
        return ", ".join(values)
    if offer.characteristic_guid:
        return offer.characteristic_guid[:8]
    return None


def derive_sku(product: OneCProduct | None, offer: OneCOffer | None, key: str) -> str:
    base = None
    if product is not None:
        base = _clean(product.article) or _clean(product.code)
    if base is None and offer is not None:
        base = _clean(offer.article)
    base = base or key.split("#", 1)[0][:8]
    if offer is not None and offer.characteristic_guid:
        suffix = _variant_suffix(offer) or ""
        base = f"{base}-{suffix.replace(', ', '-').replace(' ', '')}"
    return base[:120]


def derive_name(product: OneCProduct | None, offer: OneCOffer | None) -> str:
    base = _clean(product.name if product else None) or _clean(offer.name if offer else None)
    base = base or "Товар из 1С"
    if offer is None or not offer.characteristic_guid:
        return base[:300]
    offer_name = _clean(offer.name)
    if product is None and offer_name:
        return offer_name[:300]  # offers-only package: 1C already names the variant
    if offer_name and offer_name != base:
        return offer_name[:300]
    suffix = _variant_suffix(offer)
    return f"{base} ({suffix})"[:300] if suffix else base[:300]


def _pick_price_type(snapshot: OneCSnapshot, options: MappingOptions) -> str | None:
    if options.price_type:
        wanted = options.price_type.strip().lower()
        for type_id, (name, _currency) in snapshot.price_types.items():
            if type_id.lower() == wanted or name.lower() == wanted:
                return type_id
        return options.price_type
    for type_id, (name, _currency) in snapshot.price_types.items():
        if name.strip().lower() in {"розничная", "розничная цена", "розница"}:
            return type_id
    return next(iter(snapshot.price_types), None)


def _offer_price(
    offer: OneCOffer, price_type: str | None, snapshot: OneCSnapshot, options: MappingOptions
) -> tuple[Decimal, str | None] | None:
    if not offer.prices:
        return None
    chosen = next((p for p in offer.prices if p.price_type_id == price_type), None)
    if chosen is None:
        if price_type is not None:
            return None  # this variant has no price of the selected type: keep the current one
        chosen = offer.prices[0]
    coefficient = chosen.coefficient if chosen.coefficient > 0 else Decimal(1)
    type_currency = snapshot.price_types.get(chosen.price_type_id or "", ("", None))[1]
    currency = normalize_currency(chosen.currency or type_currency, options.default_currency)
    return _q(chosen.amount / coefficient), currency


def _selected_warehouses(snapshot: OneCSnapshot, options: MappingOptions) -> set[str] | None:
    if not options.warehouses:
        return None
    wanted = {value.strip().lower() for value in options.warehouses}
    return {
        store_id
        for store_id, name in snapshot.warehouses.items()
        if store_id.lower() in wanted or name.lower() in wanted
    } | {value for value in options.warehouses}


def _stock(offer: OneCOffer, warehouses: set[str] | None) -> Decimal | None:
    if offer.stock_by_warehouse:
        total = Decimal(0)
        for store_id, quantity in offer.stock_by_warehouse:
            if warehouses is None or store_id in warehouses:
                total += quantity
        return total
    if warehouses is None:
        return offer.total_stock
    return None


def plan_sync(snapshot: OneCSnapshot, options: MappingOptions) -> SyncPlan:
    plan = SyncPlan(skipped=snapshot.skipped, warnings=list(snapshot.warnings))
    price_type = _pick_price_type(snapshot, options)
    warehouses = _selected_warehouses(snapshot, options)
    planned_keys: set[str] = set()

    variants_of: dict[str, list[OneCOffer]] = {}
    for offer in snapshot.offers.values():
        variants_of.setdefault(offer.product_guid, []).append(offer)

    def add_product(key: str, product: OneCProduct | None, offer: OneCOffer | None) -> None:
        if product is not None and product.is_service:
            return
        price = _offer_price(offer, price_type, snapshot, options) if offer else None
        amount, currency = price if price else (None, None)
        if price is not None and currency is None:
            plan.skip(f"Offer {key}: currency is not recognised; product skipped")
            return
        if amount is not None and not (Decimal(0) <= amount < MAX_AMOUNT):
            plan.skip(f"Offer {key}: price {amount} is out of range; product skipped")
            return
        deleted = product.deleted if product is not None else False
        plan.products.append(
            PlannedProduct(
                key=key,
                sku=derive_sku(product, offer, key),
                name=derive_name(product, offer),
                price=amount,
                currency=currency,
                active=False if deleted else (True if amount is not None else None),
                unit=(offer.unit if offer else None) or (product.unit if product else None),
            )
        )
        planned_keys.add(key)
        if offer is None:
            return
        quantity = _stock(offer, warehouses)
        if quantity is None:
            return
        if quantity < 0:
            plan.warnings.append(f"Offer {key}: negative stock {quantity} in 1C counted as 0")
            quantity = Decimal(0)
        plan.stock.append(PlannedStock(key=key, quantity=_q(quantity)))

    for guid, product in snapshot.products.items():
        offers = variants_of.get(guid, [])
        with_characteristics = [o for o in offers if o.characteristic_guid]
        if with_characteristics:
            for offer in with_characteristics:
                add_product(offer.key, product, offer)
        else:
            add_product(guid, product, offers[0] if offers else None)
    # Offers whose product is not in this package (a change-only or offers-only upload).
    for offer in snapshot.offers.values():
        if offer.key not in planned_keys and offer.product_guid not in snapshot.products:
            if offer.characteristic_guid is None and any(
                o.characteristic_guid for o in variants_of.get(offer.product_guid, [])
            ):
                continue
            add_product(offer.key, None, offer)

    if options.import_documents:
        _plan_documents(snapshot, options, plan)
    return plan


def _plan_documents(snapshot: OneCSnapshot, options: MappingOptions, plan: SyncPlan) -> None:
    used_customers: set[str] = set()
    for document in snapshot.documents.values():
        if document.kind is DocumentKind.OTHER:
            plan.skip(f"Document {document.number or document.guid}: not an order or sale")
            continue
        currency = normalize_currency(document.currency, options.default_currency)
        if currency is None:
            plan.skip(f"Document {document.number or document.guid}: unknown currency")
            continue
        merged: dict[str, tuple[Decimal, Decimal]] = {}
        for line in document.lines:
            catalogue_item = snapshot.products.get(line.product_guid)
            if catalogue_item is not None and catalogue_item.is_service:
                continue
            if line.is_service or line.quantity <= 0 or line.unit_price < 0:
                continue
            key = offer_key(line.product_guid, line.characteristic_guid)
            quantity, value = merged.get(key, (Decimal(0), Decimal(0)))
            merged[key] = (quantity + line.quantity, value + line.quantity * line.unit_price)
            if key not in snapshot.offers and line.product_guid not in snapshot.products:
                # Product sold in 1C but absent from this package: create it inactive.
                plan.products.append(
                    PlannedProduct(
                        key=key,
                        sku=_clean(line.article) or key.split("#", 1)[0][:8],
                        name=_clean(line.name) or "Товар из 1С",
                        price=_q(line.unit_price),
                        currency=currency,
                        active=False,
                        unit=None,
                        auto_created=True,
                    )
                )
        lines = tuple(
            PlannedLine(key, _q(quantity), _q(value / quantity))
            for key, (quantity, value) in sorted(merged.items())
            if _q(quantity) > 0
        )
        if not lines:
            plan.skip(f"Document {document.number or document.guid}: no goods lines")
            continue
        if document.deleted or document.cancelled:
            status = OrderStatus.NEEDS_ATTENTION
        elif document.posted:
            status = OrderStatus.CONFIRMED
        else:
            status = OrderStatus.CREATED
        customer_key = document.counterparty_guid or RETAIL_CUSTOMER_KEY
        if document.counterparty_guid and document.counterparty_guid not in snapshot.counterparties:
            customer_key = document.counterparty_guid
            snapshot.counterparties.setdefault(
                document.counterparty_guid,
                OneCCounterparty(
                    guid=document.counterparty_guid,
                    name=f"Контрагент 1С {document.counterparty_guid[:8]}",
                ),
            )
        used_customers.add(customer_key)
        plan.orders.append(
            PlannedOrder(
                key=document.guid,
                number=document.number,
                status=status,
                local_time=document.date,
                currency=currency,
                customer_key=customer_key,
                lines=lines,
            )
        )
    # Deduplicate auto-created products (same item in many documents).
    unique: dict[str, PlannedProduct] = {}
    for product in plan.products:
        if product.key not in unique or not product.auto_created:
            unique[product.key] = product
    plan.products = list(unique.values())

    for guid, party in snapshot.counterparties.items():
        plan.customers.append(
            PlannedCustomer(
                key=guid,
                display_name=party.name[:200],
                contact_reference=_clean(party.contact),
            )
        )
    if RETAIL_CUSTOMER_KEY in used_customers:
        plan.customers.append(PlannedCustomer(RETAIL_CUSTOMER_KEY, RETAIL_CUSTOMER_NAME, None))
