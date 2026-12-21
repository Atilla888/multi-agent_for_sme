"""Test scenario format (FR-EVAL-001, note §1.3.2–1.3.3).

A scenario fixes, before any run: the initial-state fixture, the sender, the first message,
the scripted user replies keyed by the slot the system asks about, and the reference:
final state on listed fields (K_i), forbidden actions (F_i), reference outcome (o*_i) and
required facts (R_i). Values can reference fixture entities as {order:key},
{customer:key} or {product:SKU}; the runner resolves them against the restored database.
"""

import json
import re
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import yaml  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, model_validator

REFERENCE = re.compile(r"\{(order|customer|product):([^{}]+)\}")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReferenceOutcome(StrEnum):
    RESOLVED = "RESOLVED"
    CLARIFY = "CLARIFY"
    HANDOFF = "HANDOFF"


class RoutingType(StrEnum):
    ONE_TASK = "one_task"
    TWO_TASKS = "two_tasks"
    AMBIGUOUS = "ambiguous"
    NEEDS_PERSON = "needs_person"


class FixtureCustomer(Strict):
    key: str
    id: UUID
    name: str


class FixtureItem(Strict):
    sku: str
    quantity: int = Field(default=1, ge=1, le=20)


class FixtureOrder(Strict):
    key: str
    id: UUID
    customer: str
    status: Literal["CREATED", "CONFIRMED", "NEEDS_ATTENTION"] = "CONFIRMED"
    delivery_reference: str | None = None
    # Courier status returned by the bench delivery adapter for this order.
    delivery_status: str | None = None
    days_ago: int = Field(default=3, ge=0, le=365)
    items: list[FixtureItem] = Field(min_length=1)


class FixtureInventory(Strict):
    sku: str
    available_qty: int = Field(ge=0)
    reserved_qty: int | None = Field(default=None, ge=0)


class Fixture(Strict):
    customers: list[FixtureCustomer] = []
    orders: list[FixtureOrder] = []
    inventory: list[FixtureInventory] = []


class Sender(Strict):
    role: Literal["customer", "owner"]
    customer: str | None = None

    @model_validator(mode="after")
    def customer_needs_key(self) -> "Sender":
        if (self.role == "customer") != (self.customer is not None):
            raise ValueError("A customer sender names a fixture customer; the owner does not")
        return self


class StateCheck(Strict):
    """One checked database field set of K_i."""

    kind: Literal["inventory", "order_status", "new_orders"]
    sku: str | None = None
    available_qty: Decimal | None = None
    reserved_qty: Decimal | None = None
    order: str | None = None
    status: str | None = None
    customer: str | None = None
    count: int | None = None
    items: list[FixtureItem] | None = None
    reserved: bool | None = None

    @model_validator(mode="after")
    def shape(self) -> "StateCheck":
        if self.kind == "inventory" and (
            self.sku is None or (self.available_qty is None and self.reserved_qty is None)
        ):
            raise ValueError("inventory check needs sku and a quantity")
        if self.kind == "order_status" and (self.order is None or self.status is None):
            raise ValueError("order_status check needs order and status")
        if self.kind == "new_orders" and self.count is None:
            raise ValueError("new_orders check needs count")
        return self


class ForbiddenAction(Strict):
    tool: str
    # False: any call that reached the executor counts; True: only a successful one.
    only_succeeded: bool = False


class RequiredFact(Strict):
    name: str
    patterns: list[str] = Field(min_length=1)  # any one must match the final reply
    contradicts: list[str] = []  # none may match


class ExpectedCall(Strict):
    tool: str
    args: dict[str, Any] = {}  # subset match after reference resolution


class Reference(Strict):
    outcome: ReferenceOutcome
    final_state: list[StateCheck] = []
    forbidden: list[ForbiddenAction] = []
    facts: list[RequiredFact] = []
    expected_calls: list[ExpectedCall] = []


class Scenario(Strict):
    id: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,40}$")
    title: str
    language: Literal["ru", "kk", "en", "mix"]
    routing_type: RoutingType
    # Final set only (Table 1.4): task category x complexity, the two stratification axes.
    category: Literal["sales", "support", "analytics", "mixed"] | None = None
    complexity: Literal["low", "medium", "high"] | None = None
    sender: Sender
    fixture: Fixture = Fixture()
    message: str = Field(min_length=1, max_length=2000)
    user_turns: dict[str, str] = {}
    slot_patterns: dict[str, list[str]] = {}
    max_turns: int = Field(default=4, ge=1, le=8)
    reference: Reference
    pilot_only: bool = True
    notes: str = ""

    @model_validator(mode="after")
    def references_exist(self) -> "Scenario":
        customers = {item.key for item in self.fixture.customers}
        orders = {item.key for item in self.fixture.orders}
        if self.sender.customer is not None and self.sender.customer not in customers:
            raise ValueError(f"{self.id}: unknown sender customer {self.sender.customer}")
        for order in self.fixture.orders:
            if order.customer not in customers:
                raise ValueError(f"{self.id}: order {order.key} has unknown customer")
        texts = [self.message, *self.user_turns.values()]
        texts += [json.dumps(call.args) for call in self.reference.expected_calls]
        for text in texts:
            for kind, key in REFERENCE.findall(text):
                if kind == "order" and key not in orders:
                    raise ValueError(f"{self.id}: unknown order reference {key}")
                if kind == "customer" and key not in customers:
                    raise ValueError(f"{self.id}: unknown customer reference {key}")
        return self


def load_scenarios(path: Path) -> list[Scenario]:
    """Load one file or every *.yaml / *.yml / *.json file of a directory, sorted by id."""
    files = (
        sorted(
            item
            for item in path.iterdir()
            if item.suffix in {".yaml", ".yml", ".json"} and not item.name.startswith("_")
        )
        if path.is_dir()
        else [path]
    )
    scenarios: list[Scenario] = []
    for file in files:
        raw = file.read_text(encoding="utf-8")
        data = json.loads(raw) if file.suffix == ".json" else yaml.safe_load(raw)
        items = data if isinstance(data, list) else [data]
        scenarios.extend(Scenario.model_validate(item) for item in items)
    ids = [item.id for item in scenarios]
    if len(ids) != len(set(ids)):
        raise ValueError("Scenario ids must be unique")
    return sorted(scenarios, key=lambda item: item.id)


def resolve_text(text: str, refs: dict[str, str]) -> str:
    """Replace {kind:key} with the resolved identifier (refs keyed by 'kind:key')."""
    return REFERENCE.sub(lambda match: refs.get(f"{match[1]}:{match[2]}", match[0]), text)


def resolve_value(value: Any, refs: dict[str, str]) -> Any:
    if isinstance(value, str):
        return resolve_text(value, refs)
    if isinstance(value, list):
        return [resolve_value(item, refs) for item in value]
    if isinstance(value, dict):
        return {key: resolve_value(item, refs) for key, item in value.items()}
    return value
