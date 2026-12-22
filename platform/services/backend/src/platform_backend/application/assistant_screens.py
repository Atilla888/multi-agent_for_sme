"""Which staff screen the owner is looking at, worked out from an untrusted address.

The browser only sends the address in its address bar. Screens, filters and their values come
from the fixed lists below; anything else is dropped, and every figure is read by the server.
"""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from platform_backend.domain.models import OrderStatus

# First part of the address -> screen. Old addresses that now lead elsewhere are included.
SCREENS = {
    "overview": "home",
    "conversations": "conversations",
    "escalations": "needs_attention",
    "products": "products",
    "inventory": "products",
    "orders": "orders",
    "customers": "customers",
    "documents": "documents",
    "integrations": "channels",
    "analytics": "reports",
    "forecasts": "reports",
    "settings": "settings",
}
OTHER = "other"
# Screens that open one record by its ID -> what that record is.
RECORDS = {"orders": "order", "customers": "customer", "conversations": "conversation"}
# Filters with a closed list of values. The first value is what the screen shows by default.
CHOICES: dict[str, dict[str, tuple[str, ...]]] = {
    "orders": {"status": ("all", *(status.value for status in OrderStatus))},
    "products": {"status": ("all", "low", "out")},
    "conversations": {
        "status": ("all", "OPEN", "ESCALATED", "CLOSED"),
        "channel": ("all", "WHATSAPP", "INSTAGRAM", "TELEGRAM", "WEB"),
    },
    "reports": {"range": ("30d", "7d", "90d", "year", "all")},
}
SEARCHABLE = frozenset({"orders", "products", "customers"})
MAX_PATH = 1000
MAX_SEARCH = 120


@dataclass(frozen=True)
class Screen:
    key: str
    record_id: UUID | None = None
    # The address names a record, but not by a usable ID.
    bad_record: bool = False
    filters: dict[str, Any] = field(default_factory=dict)

    @property
    def record(self) -> str | None:
        """"order", "customer" or "conversation" when one is open."""
        return RECORDS.get(self.key) if self.record_id else None

    def as_metadata(self) -> dict[str, str | None]:
        return {"key": self.key, "record_id": str(self.record_id) if self.record_id else None}


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


def _filters(key: str, query: str) -> dict[str, Any]:
    try:
        values = {name: items[0].strip() for name, items in parse_qs(query).items()}
    except ValueError:
        values = {}
    found: dict[str, Any] = {
        name: values[name] if values.get(name) in allowed else allowed[0]
        for name, allowed in CHOICES.get(key, {}).items()
    }
    if key in SEARCHABLE:
        found["q"] = values.get("q", "")[:MAX_SEARCH].replace("\x00", "")
        page = values.get("page", "")
        found["page"] = int(page) if page.isascii() and page.isdigit() and len(page) <= 4 else 1
        found["page"] = max(found["page"], 1)
    if key == "products":
        found["product"] = _uuid(values.get("product", ""))
    return found


def resolve_screen(path: str) -> Screen:
    try:
        address = urlsplit(path[:MAX_PATH])
    except ValueError:
        return Screen(OTHER)
    if address.scheme or address.netloc or not address.path.startswith("/"):
        return Screen(OTHER)
    first, *rest = [part for part in address.path.split("/") if part] or [""]
    key = SCREENS.get(first, OTHER)
    if key == OTHER:
        return Screen(OTHER)
    if rest and key in RECORDS:
        record_id = _uuid(rest[0]) if len(rest) == 1 else None
        return Screen(key, record_id, bad_record=record_id is None)
    return Screen(key, filters=_filters(key, address.query))
