"""What the owner's assistant is told: the shop in figures, and the open screen's own data.

Everything here is read by the server for the signed-in owner. Customers' names and messages
are included only for the record that is open; phone numbers, e-mail addresses and messenger IDs
never are.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from platform_backend.application.assistant_screens import Screen
from platform_backend.application.sales_summary import SalesHistory, period_for, plain
from platform_backend.domain.catalog import product_model
from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure
from platform_backend.domain.models import Order, OrderStatus
from platform_backend.repositories.postgres import LOW_STOCK_MAX, PostgresRepository
from platform_backend.security.policy import require_customer_access

LIST_ROWS = 50  # what the staff lists show per page
MAX_MODELS = 60
MAX_RESTOCK = 20
MAX_MESSAGE = 400
MAX_RULES = 6000
# The Reports filter in words; "90d" is 13 calendar weeks, not 90 days.
PERIODS = {
    "7d": "7 days",
    "30d": "30 days",
    "90d": "3 months",
    "year": "year (the last 12 months)",
    "all": "all time",
}

_E_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_HANDLE = re.compile(r"(?<![\w@])@\w{3,}")
# "+7 701 123-45-67", "8(701)1234567", or any unbroken run of 10 or more digits.
_PHONE = re.compile(
    r"(?<![\w-])(?:\+\d[\d\s().-]{8,18}\d|[78][\s(.-]{0,2}\d{3}[\s).-]{0,2}\d{3}[\s.-]?\d{2}"
    r"[\s.-]?\d{2}|\d{10,})(?![\w-])"
)


def redact(text: str) -> str:
    """Free text without phone numbers, e-mail addresses and messenger names."""
    return _PHONE.sub("[phone]", _HANDLE.sub("[contact]", _E_MAIL.sub("[contact]", text)))


def _clip(text: str | None, limit: int = MAX_MESSAGE) -> str | None:
    if not text:
        return None
    clean = redact(" ".join(text.split()))
    return clean if len(clean) <= limit else f"{clean[:limit]}…"


def _table(columns: Iterable[str], rows: Iterable[Iterable[Any]]) -> dict[str, Any]:
    return {"columns": list(columns), "rows": [list(row) for row in rows]}


@dataclass(frozen=True)
class Link:
    """Somewhere the answer may send the owner: a screen, or one record on it."""

    target: str
    id: UUID | None = None
    label: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "target": self.target,
            "id": str(self.id) if self.id else None,
            "label": self.label,
        }


SCREEN_LINKS = {
    "home": "Home: what needs the owner, sales of the last 30 days, newest orders",
    "conversations": "Inbox: chats with customers; replies are written there",
    "needs_attention": "Chats the customer assistant handed to a person",
    "products": "Products and stock: prices and how many are left",
    "products_low": "Products and stock, only the ones running low",
    "products_out": "Products and stock, only the ones out of stock",
    "orders": "All orders; one can be created there",
    "orders_waiting": "Orders that need a person's decision",
    "customers": "Customers with their orders and chats",
    "documents": "Product and sales uploads, and the shop's rules for the customer assistant",
    "channels": "Connecting WhatsApp, Telegram and Instagram",
    "reports": "Reports: sales by period, best models, forecast",
    "settings": "The shop's name and the owner's own name",
}


class FactsReader:
    """Reads the facts for one question inside one transaction of the owner's business."""

    def __init__(
        self,
        principal: PrincipalContext,
        repository: PostgresRepository,
        now: datetime,
        channel_connected: Callable[[str], bool],
    ) -> None:
        self._principal = principal
        self._repository = repository
        self._channel_connected = channel_connected
        profile = repository.get_business_profile() or {}
        self.shop_name = str(profile.get("name") or "")
        try:
            self.zone = ZoneInfo(str(profile.get("timezone") or "UTC"))
        except (ZoneInfoNotFoundError, ValueError):
            self.zone = ZoneInfo("UTC")
        self.now = now.astimezone(self.zone)
        self.sales = SalesHistory(repository.facts.sales_by_day())
        since = self._period_start("30d")
        self._products = repository.facts.products_with_stock(since)
        self.links: dict[str, Link] = {key: Link(key) for key in SCREEN_LINKS}

    # -- the whole shop --------------------------------------------------------------------------

    def business(self) -> dict[str, Any]:
        counts = self._repository.attention_counts(None)
        statuses = self._repository.facts.orders_by_status()
        return {
            "shop": {
                "name": self.shop_name,
                "currency": self.sales.currency,
                "timezone": str(self.zone),
                "today": f"{self.now:%Y-%m-%d %A}",
            },
            "sales": self._sales(),
            "orders_by_status": {
                status.value: statuses.get(status.value, 0) for status in OrderStatus
            },
            "waiting_for_a_person": {
                "orders": counts.get("orders", 0),
                "conversations": counts.get("conversations", 0),
            },
            "stock": self._stock(),
            "customers": self._repository.facts.customer_counts(),
        }

    def _sales(self) -> dict[str, Any]:
        first, last = self.sales.first, self.sales.last
        if first is None or last is None:
            return {"available": False, "note": "The shop has no confirmed sales yet."}
        month = period_for("30d", first, last)
        return {
            "available": True,
            "first_day_with_sales": str(first),
            "last_day_with_sales": str(last),
            "last_7_days": self.sales.compared(*period_for("7d", first, last)),
            "last_30_days": self.sales.compared(*month),
            "last_14_days_by_day": self.sales.by_day(max(first, last - timedelta(13)), last),
            "by_month": self.sales.by_month(25),
            "top_models_last_30_days": self._top_models(*month[0]),
            "not_counted_currencies": self.sales.other_currencies,
        }

    def _bounds(self, start: Any, end: Any) -> tuple[datetime, datetime]:
        return (
            datetime.combine(start, time.min, self.zone),
            datetime.combine(end + timedelta(1), time.min, self.zone),
        )

    def _period_start(self, name: str) -> datetime | None:
        if self.sales.first is None or self.sales.last is None:
            return None
        (start, end), _ = period_for(name, self.sales.first, self.sales.last)
        return self._bounds(start, end)[0]

    def _top_models(self, start: Any, end: Any) -> dict[str, Any]:
        rows = self._repository.sales_breakdown(*self._bounds(start, end), 10)["top_models"]
        return _table(
            ("model", "units", "revenue"),
            ((row["model"], plain(row["units"]), plain(row["value"])) for row in rows),
        )

    def _stock(self) -> dict[str, Any]:
        on_sale = [row for row in self._products if row["active"]]
        recorded = [row for row in on_sale if row["available_qty"] is not None]
        out = [row for row in recorded if row["available_qty"] == 0]
        low = [row for row in recorded if 0 < row["available_qty"] <= LOW_STOCK_MAX]
        models: dict[str, list[Decimal]] = {}
        for row in recorded:
            model = models.setdefault(product_model(row["name"]), [Decimal(0), Decimal(0)])
            model[0] += row["available_qty"]
            model[1] += row["sold"]
        ranked = sorted(models.items(), key=lambda item: (-item[1][1], item[0]))
        restock = sorted(
            (row for row in (*out, *low) if row["sold"] > 0),
            key=lambda row: (-row["sold"], row["available_qty"], row["name"]),
        )
        return {
            "products_total": len(self._products),
            "products_on_sale": len(on_sale),
            "units_available": plain(sum((row["available_qty"] for row in recorded), Decimal(0))),
            "out_of_stock": len(out),
            "running_low": len(low),
            "running_low_means": f"1 to {LOW_STOCK_MAX} left",
            "sold_well_and_running_out": _table(
                ("product", "left", "sold_last_30_days"),
                (
                    (row["name"], plain(row["available_qty"]), plain(row["sold"]))
                    for row in restock[:MAX_RESTOCK]
                ),
            ),
            "by_model": _table(
                ("model", "left_in_all_sizes", "sold_last_30_days"),
                ((name, plain(left), plain(sold)) for name, (left, sold) in ranked[:MAX_MODELS]),
            ),
            "models_not_listed": max(0, len(ranked) - MAX_MODELS),
        }

    def forecast_as_of(self) -> str | None:
        """Where a forecast starts: the day after the sales history ends."""
        if self.sales.last is None:
            return None
        return datetime.combine(self.sales.last + timedelta(1), time.min, self.zone).isoformat()

    # -- the open screen -------------------------------------------------------------------------

    def screen(self, screen: Screen) -> dict[str, Any]:
        """The data of the open screen; an unknown or foreign record reads as not found."""
        readers: dict[str, Callable[[Screen], dict[str, Any]]] = {
            "home": lambda _: {"newest_orders": self._order_rows(limit=5)},
            "orders": self._orders_screen,
            "products": self._products_screen,
            "customers": self._customers_screen,
            "conversations": self._conversations_screen,
            "needs_attention": lambda _: self._conversation_list({"status": "ESCALATED"}),
            "reports": self._reports_screen,
            "documents": lambda _: self._documents_screen(),
            "channels": lambda _: {"channels": self._channels()},
        }
        if screen.bad_record:
            return {"record": "not found"}
        reader = readers.get(screen.key)
        if reader is None:
            return {}
        try:
            return reader(screen)
        except DomainFailure:
            return {"record": "not found"}

    def _link(self, target: str, record_id: UUID, label: str | None = None) -> str:
        ref = f"{target}:{sum(link.target == target for link in self.links.values()) + 1}"
        self.links[ref] = Link(target, record_id, label)
        return ref

    def _when(self, moment: datetime | None) -> str | None:
        return f"{moment.astimezone(self.zone):%Y-%m-%d %H:%M}" if moment else None

    def _order_rows(
        self,
        *,
        limit: int,
        status: str | None = None,
        query: str | None = None,
        customer_id: UUID | None = None,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self._repository.list_orders(limit, status, query, customer_id, offset)
        return _table(
            ("ref", "number", "created", "status", "total", "currency", "items"),
            (
                (
                    self._link("order", row["id"], row["delivery_reference"]),
                    row["delivery_reference"],
                    self._when(row["created_at"]),
                    row["status"],
                    plain(row["total_amount"]),
                    row["currency"],
                    _clip(row["item_summary"], 200),
                )
                for row in rows
            ),
        )

    def _orders_screen(self, screen: Screen) -> dict[str, Any]:
        if screen.record_id:
            return self.order(screen.record_id, personal=True)
        status, query, page = (screen.filters[name] for name in ("status", "q", "page"))
        return {
            "filter_status": status,
            # What was typed may be a customer's name or phone, so only the fact is passed on.
            "search_applied": bool(query),
            "page": page,
            "orders_on_this_page": self._order_rows(
                limit=LIST_ROWS,
                status=None if status == "all" else status,
                query=query or None,
                offset=(page - 1) * LIST_ROWS,
            ),
        }

    def order(self, order_id: UUID, *, personal: bool) -> dict[str, Any]:
        """One order with what stops it. ``personal`` adds the customer, for the open order."""
        order = self._repository.get_order(order_id)
        if order is None:
            return {"record": "not found"}
        require_customer_access(self._principal, self._repository, order.customer_id)
        product_ids = [item.product_id for item in order.items]
        names = self._repository.product_names(product_ids)
        available = self._repository.available_quantities(product_ids)
        lines, short = [], []
        for item in order.items:
            name = names.get(item.product_id) or "unknown product"
            free = available.get(item.product_id)
            needed = max(item.quantity - item.reserved_qty, Decimal(0))
            if needed == 0:
                state = "already set aside"
            elif free is None:
                state = "stock not recorded"
            elif free >= needed:
                state = "enough in stock"
            else:
                state = "not enough in stock"
            if state in {"stock not recorded", "not enough in stock"}:
                short.append(name)
            lines.append(
                (
                    name,
                    plain(item.quantity),
                    plain(item.price.amount),
                    plain(item.reserved_qty),
                    None if free is None else plain(free),
                    state,
                )
            )
        undecided = order.status in {OrderStatus.CREATED, OrderStatus.NEEDS_ATTENTION}
        facts: dict[str, Any] = {
            "ref": self._link("order", order.id, order.delivery_reference),
            "number": order.delivery_reference,
            "status": order.status.value,
            "created": self._when(order.created_at),
            "days_since_created": (self.now.date() - order.created_at.astimezone(self.zone).date())
            .days,
            "total": plain(sum((i.quantity * i.price.amount for i in order.items), Decimal(0))),
            "currency": order.currency,
            "lines": _table(
                ("product", "ordered", "unit_price", "set_aside", "free_in_stock", "state"), lines
            ),
            "decision": self._decision(undecided, short),
        }
        if short:
            facts["replacements_in_stock"] = self._replacements(short)
        if personal:
            facts.update(self._order_customer(order))
        return facts

    @staticmethod
    def _decision(undecided: bool, short: list[str]) -> dict[str, Any]:
        if not undecided:
            return {"waits_for_a_person": False, "note": "Already settled; nothing to decide."}
        if short:
            return {
                "waits_for_a_person": True,
                "can_be_confirmed_now": False,
                "blocked_by": short,
                "options_on_the_order_page": [
                    "write to the customer and offer a replacement",
                    "cancel the order",
                    "confirm it later, once the products are in stock",
                ],
            }
        return {
            "waits_for_a_person": True,
            "can_be_confirmed_now": True,
            "note": "Every product is in stock. The records do not say why the order was left "
            "for a person, unless a message or a line below explains it.",
            "options_on_the_order_page": [
                "confirm the order, which sets the products aside",
                "write to the customer to check the order is still wanted",
                "cancel the order",
            ],
        }

    def _replacements(self, names: list[str]) -> dict[str, Any]:
        """The same models in other sizes and colours that can be offered instead."""
        models = {product_model(name) for name in names}
        sizes = {number for name in names for number in _variant_numbers(name)}
        rows = [
            (row["name"], plain(row["available_qty"]))
            for row in self._products
            if row["active"] and row["available_qty"] and product_model(row["name"]) in models
        ]
        rows.sort(key=lambda row: not sizes & _variant_numbers(row[0]))  # The same size first.
        return _table(("product", "left"), rows[:30])

    def _order_customer(self, order: Order) -> dict[str, Any]:
        customer = self._repository.get_customer(order.customer_id)
        identity = self._repository.get_customer_primary_identity(order.customer_id)
        chat = self._repository.find_open_customer_conversation(order.customer_id)
        facts: dict[str, Any] = {
            "customer": {
                "ref": self._link("customer", order.customer_id),
                "name": _clip(customer.display_name if customer else None, 100),
                "messenger": self._messenger(identity["channel"] if identity else None),
            }
        }
        if chat:
            facts["open_chat"] = {
                "ref": self._link("conversation", chat),
                "last_messages": self._messages(chat, 6),
            }
        return facts

    def _messenger(self, channel: str | None) -> dict[str, Any] | None:
        if channel is None:
            return None
        connected = self._channel_connected(channel)
        facts: dict[str, Any] = {"channel": channel, "connected_to_the_shop": connected}
        if not connected:
            facts["note"] = (
                "The shop has not connected this messenger, so replies do not reach the customer. "
                "The owner connects it on the Channels screen."
            )
        return facts

    def _messages(self, conversation_id: UUID, limit: int) -> list[dict[str, Any]]:
        return [
            {
                "from": "customer" if row["direction"] == "INBOUND" else "shop",
                "at": self._when(row["created_at"]),
                "delivery": row["status"] if row["direction"] == "OUTBOUND" else None,
                "text": _clip(row["body"]),
            }
            for row in self._repository.list_conversation_messages(conversation_id, limit)
        ]

    def _products_screen(self, screen: Screen) -> dict[str, Any]:
        filters = screen.filters
        level = None if filters["status"] == "all" else filters["status"].upper()
        rows = self._repository.catalog(
            LIST_ROWS,
            (filters["page"] - 1) * LIST_ROWS,
            filters["q"] or None,
            level,
            filters["product"],
        )
        return {
            "filter": filters["status"],
            "search": redact(filters["q"]) or None,
            "page": filters["page"],
            "counts": self._repository.catalog_counts(filters["q"] or None, filters["product"]),
            "products_on_this_page": _table(
                ("product", "price", "currency", "left", "set_aside", "on_sale"),
                (
                    (
                        row["name"],
                        plain(row["unit_price"]),
                        row["currency"],
                        None if row["available_qty"] is None else plain(row["available_qty"]),
                        None if row["reserved_qty"] is None else plain(row["reserved_qty"]),
                        row["active"],
                    )
                    for row in rows
                ),
            ),
        }

    def _customers_screen(self, screen: Screen) -> dict[str, Any]:
        if not screen.record_id:
            return {
                "search_applied": bool(screen.filters["q"]),
                "page": screen.filters["page"],
                "note": "Names are not passed to the assistant from a list; open a customer.",
            }
        customer_id = screen.record_id
        require_customer_access(self._principal, self._repository, customer_id)
        customer = self._repository.get_customer(customer_id)
        if customer is None:
            return {"record": "not found"}
        identity = self._repository.get_customer_primary_identity(customer_id)
        orders = self._repository.list_orders(LIST_ROWS, None, None, customer_id)
        bought = [row for row in orders if row["status"] == OrderStatus.CONFIRMED.value]
        chats = self._repository.list_customer_conversations(customer_id, 5)
        return {
            "name": _clip(customer.display_name, 100),
            "messenger": self._messenger(identity["channel"] if identity else None),
            "orders_counted": len(orders),
            "more_orders_exist": len(orders) == LIST_ROWS,
            "confirmed_orders": len(bought),
            "confirmed_total": plain(sum((row["total_amount"] for row in bought), Decimal(0))),
            "newest_orders": self._order_rows(limit=10, customer_id=customer_id),
            "chats": [
                {
                    "ref": self._link("conversation", row["id"]),
                    "status": row["status"],
                    "last_messages": self._messages(row["id"], 6),
                }
                for row in chats
            ],
        }

    def _conversations_screen(self, screen: Screen) -> dict[str, Any]:
        if not screen.record_id:
            return self._conversation_list(screen.filters)
        row = self._repository.get_conversation_detail(screen.record_id)
        if row is None or row["customer_id"] is None:
            return {"record": "not found"}
        require_customer_access(self._principal, self._repository, row["customer_id"])
        runs = self._repository.list_conversation_runs(screen.record_id, 5)
        return {
            "status": row["status"],
            "customer": {
                "ref": self._link("customer", row["customer_id"]),
                "name": _clip(row["customer_name"], 100),
                "messenger": self._messenger(row["channel"]),
            },
            "messages": self._messages(screen.record_id, 30),
            "customer_assistant_runs_newest_first": [
                {
                    "at": self._when(run["created_at"]),
                    "status": run["status"],
                    "outcome": run["reason_code"],
                }
                for run in runs
            ],
            "customer_orders": self._order_rows(limit=5, customer_id=row["customer_id"]),
        }

    def _conversation_list(self, filters: dict[str, Any]) -> dict[str, Any]:
        status = filters.get("status", "all")
        channel = filters.get("channel", "all")
        rows = [
            row
            for row in self._repository.list_conversations(
                LIST_ROWS, None if status == "all" else status, None
            )
            if channel in {"all", row["channel"]}
        ]
        return {
            "filter_status": status,
            "filter_channel": channel,
            "all_conversations_by_status": self._repository.facts.conversations_by_status(),
            "listed": _table(
                ("ref", "channel", "status", "last_message_at", "last_message_from"),
                (
                    (
                        self._link("conversation", row["id"]),
                        row["channel"],
                        row["status"],
                        self._when(row["last_at"]),
                        "customer" if row["last_direction"] == "INBOUND" else "shop",
                    )
                    for row in rows
                ),
            ),
        }

    def _reports_screen(self, screen: Screen) -> dict[str, Any]:
        first, last = self.sales.first, self.sales.last
        name = screen.filters["range"]
        if first is None or last is None:
            return {"period": PERIODS[name], "sales": None}
        period, previous = period_for(name, first, last)
        return {
            "period": PERIODS[name],
            **self.sales.compared(period, previous),
            "top_models": self._top_models(*period),
            "weekdays": self.sales.weekdays(*period),
            "best_days": self.sales.best_days(*period, 5),
        }

    def _documents_screen(self) -> dict[str, Any]:
        overview = self._repository.store_importer.overview()
        return {
            "products_on_sale": overview["products"],
            "products_in_stock": overview["in_stock"],
            "stock_updated": self._when(overview["stock_updated_at"]),
            "orders_loaded": overview["sales"],
            "last_order_at": self._when(overview["last_sale_at"]),
        }

    def _channels(self) -> dict[str, Any]:
        rows = {
            row["channel"]: row
            for row in reversed(self._repository.channel_integrations())
            if row["enabled"]
        }
        return _table(
            ("channel", "connected", "last_customer_message_at"),
            (
                (
                    channel,
                    self._channel_connected(channel),
                    self._when(rows[channel].get("last_message_at")) if channel in rows else None,
                )
                for channel in ("WHATSAPP", "TELEGRAM", "INSTAGRAM")
            ),
        )

    # -- what the question itself names ----------------------------------------------------------

    def orders_named_in(self, question: str, open_order: UUID | None) -> list[dict[str, Any]]:
        """Orders the question names by number, without their customers."""
        words = {word.strip(".-") for word in re.findall(r"[\w-]{3,40}", question)}
        numbers = [word for word in words if any(char.isdigit() for char in word)][:20]
        found = self._repository.facts.orders_numbered(numbers)
        return [self.order(item, personal=False) for item in found if item != open_order]

    def rules(self, question: str, screen: Screen) -> dict[str, Any]:
        """The shop's rules: all titles, and the text of those the question is about."""
        titles = self._repository.facts.rule_titles()
        words = _stems(question)
        texts: dict[str, str] = {}
        room = MAX_RULES
        for row in titles:
            if screen.key != "documents" and not words & _stems(row["title"]):
                continue
            text = redact(_joined(self._repository.facts.rule_chunks(row["id"], 12)))[:room]
            if text:
                texts[row["title"]] = text
                room -= len(text)
        return {"titles": [row["title"] for row in titles], "texts": texts}


def _variant_numbers(name: str) -> set[str]:
    """Numbers of a product name outside its model, i.e. the size."""
    return set(re.findall(r"\d+(?:[.,]\d+)?", name.removeprefix(product_model(name))))


def _stems(text: str) -> set[str]:
    """Word beginnings, so "возврату" meets "Правила возврата"."""
    return {word[:5] for word in re.findall(r"\w{5,}", text.lower())}


def _joined(chunks: list[str]) -> str:
    """Indexed pieces back as one text; each piece repeats the end of the one before."""
    text = ""
    for chunk in chunks:
        longest = min(len(text), len(chunk))
        overlap = next((n for n in range(longest, 0, -1) if text.endswith(chunk[:n])), 0)
        text += chunk[overlap:]
    return text
