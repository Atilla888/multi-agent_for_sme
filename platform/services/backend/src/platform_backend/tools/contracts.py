"""Exactly ten frozen, strict model-facing tool input contracts."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FindProductInput(StrictInput):
    query: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=20, ge=1, le=50)
    cursor: str | None = Field(default=None, max_length=1000)


class CheckInventoryInput(StrictInput):
    product_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)


class FindCustomerInput(StrictInput):
    customer_id: UUID | None = None


class GetOrderInput(StrictInput):
    order_id: UUID


class OrderLineInput(StrictInput):
    product_id: UUID
    quantity: str = Field(pattern=r"^[0-9]+(?:\.[0-9]{1,4})?$")
    quoted_product_version: int = Field(ge=1)

    @field_validator("quantity", mode="before")
    @classmethod
    def _quantity_as_text(cls, value: Any) -> Any:
        # Models send 1 as often as "1"; a whole positive number means the same quantity.
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        return value


class CreateOrderInput(StrictInput):
    customer_id: UUID
    items: tuple[OrderLineInput, ...] = Field(min_length=1, max_length=50)


class UpdateOrderPatch(StrictInput):
    """No editable fields are approved under E02 yet."""


class UpdateOrderInput(StrictInput):
    order_id: UUID
    expected_version: int = Field(ge=1)
    patch: UpdateOrderPatch


class ReserveInventoryInput(StrictInput):
    order_id: UUID
    expected_order_version: int = Field(ge=1)
    expected_inventory_versions: dict[UUID, int] = Field(min_length=1, max_length=50)


class GetDeliveryStatusInput(StrictInput):
    order_id: UUID


class GetSalesReportInput(StrictInput):
    from_at: datetime
    to_at: datetime
    granularity: Literal["DAY", "WEEK", "MONTH"]
    target_definition: Literal["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]
    product_id: UUID | None = None


class ForecastSalesInput(StrictInput):
    as_of: datetime
    horizon: int = Field(ge=1)
    granularity: Literal["DAY", "WEEK", "MONTH"]
    target_definition: Literal["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]
    product_id: UUID | None = None


TOOL_INPUTS: dict[str, type[StrictInput]] = {
    "find_product": FindProductInput,
    "check_inventory": CheckInventoryInput,
    "find_customer": FindCustomerInput,
    "get_order": GetOrderInput,
    "create_order": CreateOrderInput,
    "update_order": UpdateOrderInput,
    "reserve_inventory": ReserveInventoryInput,
    "get_delivery_status": GetDeliveryStatusInput,
    "get_sales_report": GetSalesReportInput,
    "forecast_sales": ForecastSalesInput,
}


class ResultStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"


class ToolError(BaseModel):
    code: str
    safe_message: str
    retryable: bool = False
    reconciliation_required: bool = False
    detail: str | None = None


class ToolResult(BaseModel):
    schema_version: Literal["v1"] = "v1"
    tool_call_id: UUID
    status: ResultStatus
    data: dict[str, Any] | None = None
    error: ToolError | None = None
    resource_versions: dict[str, int] = Field(default_factory=dict)
    observed_at: datetime
    source_refs: tuple[str, ...] = ()


# What each tool returns and when to call it. The model sees only these descriptions
# and the input schemas, so a vague description makes it pick the wrong tool
# (pilot 2026-12-21: "where is my order?" answered with get_order, not delivery).
TOOL_DESCRIPTIONS: dict[str, str] = {
    "find_product": (
        "Search the shop catalog by words of the product name or by SKU. Returns matching "
        "products with id, SKU, name, unit price and version. Product names are in English "
        "(brand, model, colour such as White/Black, size as 'EU 42'); write the query in "
        "English words, e.g. 'Samba White 42'. Call it first whenever a customer names a "
        "product. It does not show stock: call check_inventory next. A product marked "
        "discontinued is no longer sold: tell the customer it is not available (нет в "
        "наличии) and offer an available alternative; never order it."
    ),
    "check_inventory": (
        "Return the available and reserved quantity for up to 50 product ids from "
        "find_product. Call it for every 'do you have / is it in stock / есть ли' question; "
        "available 0 means out of stock. Checking stock does not reserve it."
    ),
    "find_customer": (
        "Return the current customer's profile (id and name). Call it before create_order "
        "to get the customer_id."
    ),
    "get_order": (
        "Return an order's status, lines, quantities, prices and version, and its delivery "
        "state (delivery.provider_status, e.g. IN_TRANSIT or DELIVERED). Use it for any "
        "question about an order, including where it is or when it arrives; always tell the "
        "customer the delivery state when the question is about the order's whereabouts."
    ),
    "create_order": (
        "Create a new order for the customer from product ids, quantities and the product "
        "version seen in find_product. Writes data: only after the customer explicitly "
        'confirmed the exact items and price. Arguments: {"customer_id": <id from '
        'find_customer>, "items": [{"product_id": <the product\'s UUID id from '
        'find_product, not its SKU>, "quantity": "1", "quoted_product_version": '
        "<its version from find_product>}]}. If find_product is not in this turn's "
        "results, call it again to get the id and version."
    ),
    "update_order": (
        "Change an existing order. No changes are approved yet, so size changes, "
        "cancellations and returns go to a person instead."
    ),
    "reserve_inventory": (
        "Reserve stock for a created order, using the order and inventory versions. "
        "Writes data: only after the order exists and the customer confirmed it."
    ),
    "get_delivery_status": (
        "Return where an order is in delivery: status (e.g. IN_TRANSIT, DELIVERED), "
        "carrier reference and dates. Call it for every 'where is my order / when will it "
        "arrive / has it shipped / қайда' question, even if you already called get_order."
    ),
    "get_sales_report": (
        "Owner only. Return confirmed-order units or value for a period, split by day, "
        "week or month. Use it for past sales questions; confirmed orders are not revenue. "
        "from_at and to_at are read as the shop's calendar days (Asia/Almaty): for 1-7 "
        "December send from_at 2025-12-01T00:00:00+05:00 and to_at 2025-12-07T23:59:59+05:00. "
        "The whole period's total is the sum of the series values."
    ),
    "forecast_sales": (
        "Owner only. Forecast confirmed-order units or value for the next periods after "
        "as_of, with uncertainty. Use it for questions about future sales."
    ),
}


def tool_description(name: str) -> str:
    return TOOL_DESCRIPTIONS.get(name, f"Business tool {name}")
