"""Purpose-specific public read DTOs; decimals remain exact strings."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from platform_backend.domain.models import OrderStatus

# Built-in channels are TELEGRAM, WHATSAPP, INSTAGRAM and WEB; config-defined messengers
# (channels/generic.py) add their own upper-case names.
ChannelName = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{1,31}$")]


class ReadDto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PrincipalDto(ReadDto):
    subject: UUID
    kind: Literal["USER"]
    role: Literal["OWNER", "OPERATOR", "PLATFORM_ADMIN"]
    business_id: UUID
    business_name: str | None
    # The name this person chose for their own profile; null until they set one.
    display_name: str | None
    expires_at: datetime


class ProfileNameDto(ReadDto):
    display_name: str


class ProfileRenameDto(ReadDto):
    display_name: str


class BusinessProfileDto(ReadDto):
    id: UUID
    name: str
    timezone: str
    version: int


class BusinessRenameDto(ReadDto):
    name: str
    version: int


class ProductDto(ReadDto):
    id: UUID
    sku: str
    name: str
    unit_price: str
    currency: str
    active: bool
    version: int


class ProductPageDto(ReadDto):
    items: list[ProductDto]
    next_name: str | None
    next_id: UUID | None


class InventoryDto(ReadDto):
    id: UUID
    product_id: UUID
    available_quantity: str
    reserved_quantity: str
    version: int
    observed_at: datetime


class InventoryPageDto(ReadDto):
    items: list[InventoryDto]


class OrderItemDto(ReadDto):
    id: UUID
    product_id: UUID
    product_name: str | None = None
    quantity: str
    reserved_quantity: str
    unit_price: str
    version: int
    # Free stock now, next to what is already reserved; None when stock is not recorded.
    available_quantity: str | None = None


class OrderDto(ReadDto):
    id: UUID
    customer_id: UUID
    customer_name: str | None = None
    status: OrderStatus
    currency: str
    version: int
    created_at: datetime
    delivery_reference: str | None
    items: list[OrderItemDto]
    # How to reach the customer: their messenger, whether the shop can send there now, and
    # the open conversation if there is one.
    channel: ChannelName | None = None
    channel_connected: bool = False
    conversation_id: UUID | None = None


class OrderVersionRequest(ReadDto):
    version: int = Field(ge=1)


class OrderSummaryDto(ReadDto):
    id: UUID
    customer_id: UUID
    customer_name: str | None = None
    channel: ChannelName | None = None
    external_user_id: str | None = None
    status: OrderStatus
    currency: str
    total_amount: str
    total_quantity: str
    reserved_quantity: str
    item_summary: str
    version: int
    created_at: datetime
    updated_at: datetime
    delivery_reference: str | None = None


class OrderPageDto(ReadDto):
    items: list[OrderSummaryDto]
    products: list[ProductDto] = []


class AttentionDto(ReadDto):
    conversations: int
    orders: int
    total: int


class CatalogItemDto(ReadDto):
    id: UUID
    name: str
    unit_price: str
    currency: str
    active: bool
    available_quantity: str | None
    reserved_quantity: str | None
    observed_at: datetime | None


class CatalogCountsDto(ReadDto):
    all: int
    low: int
    out: int


class CatalogPageDto(ReadDto):
    items: list[CatalogItemDto]
    counts: CatalogCountsDto
    low_stock_max: int


class SalesPointDto(ReadDto):
    period: datetime
    currency: str
    value: str


class SalesReportDto(ReadDto):
    series: list[SalesPointDto]
    target_definition: Literal["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"]
    included_statuses: list[Literal["CONFIRMED"]]
    event_timestamp: Literal["orders.created_at"]
    cutoff: datetime
    as_of: datetime
    granularity: Literal["DAY", "WEEK", "MONTH"]
    currency_scope: Literal["PER_CURRENCY"]
    product_id: UUID | None


class ConversationSummaryDto(ReadDto):
    id: UUID
    customer_id: UUID
    customer_name: str | None
    channel: ChannelName | None
    status: Literal["OPEN", "ESCALATED", "CLOSED"]
    last_message: str | None
    last_direction: Literal["INBOUND", "OUTBOUND"] | None
    last_at: datetime | None
    run_status: Literal["RUNNING", "WAITING_HUMAN", "SUCCEEDED", "FAILED"] | None
    active_agent: Literal["Consultant", "Support", "Analytics"] | None
    outcome: str | None
    version: int
    updated_at: datetime


class CustomerDto(ReadDto):
    id: UUID
    display_name: str | None
    version: int
    channel: ChannelName | None = None
    external_user_id: str | None = None
    conversations: list[ConversationSummaryDto] = []
    orders: list[OrderSummaryDto] = []
    products: list[ProductDto] = []


class CustomerSummaryDto(ReadDto):
    id: UUID
    display_name: str | None
    channel: ChannelName | None = None
    external_user_id: str | None = None
    conversation_count: int = 0
    order_count: int = 0
    version: int
    created_at: datetime
    updated_at: datetime


class CustomerPageDto(ReadDto):
    items: list[CustomerSummaryDto]


class ConversationOpenedDto(ReadDto):
    id: UUID
    customer_id: UUID
    channel: ChannelName | None
    status: Literal["OPEN", "ESCALATED", "CLOSED"]
    created: bool


class ConversationReplyRequest(ReadDto):
    body: str = Field(min_length=1, max_length=2000)


class ConversationEditMessageRequest(ReadDto):
    body: str = Field(min_length=1, max_length=2000)
    notify_whatsapp: bool = True


class ConversationClearResponse(ReadDto):
    cleared: bool


class StaffOrderLineInput(ReadDto):
    product_id: UUID
    quantity: str = Field(min_length=1, max_length=32)


class StaffCreateOrderRequest(ReadDto):
    customer_id: UUID
    items: list[StaffOrderLineInput] = Field(min_length=1, max_length=50)
    reserve_inventory: bool = True


class ConversationPageDto(ReadDto):
    items: list[ConversationSummaryDto]


class ConversationMessageDto(ReadDto):
    id: UUID
    direction: Literal["INBOUND", "OUTBOUND"]
    body: str
    status: str
    created_at: datetime
    edited: bool = False


class ConversationRunDto(ReadDto):
    id: UUID
    status: Literal["RUNNING", "WAITING_HUMAN", "SUCCEEDED", "FAILED"]
    active_agent: Literal["Consultant", "Support", "Analytics"] | None
    # Every agent that answered in the run, in order; two when the router split the message.
    agents: list[Literal["Consultant", "Support", "Analytics"]] = []
    outcome: str | None
    handoff_count: int
    mode: Literal["SINGLE", "STATIC_MULTI", "ADAPTIVE_MULTI"]
    routing_confidence: Literal["HIGH", "MEDIUM", "LOW", "UNKNOWN"]
    created_at: datetime


class ConversationDetailDto(ReadDto):
    conversation: ConversationSummaryDto
    messages: list[ConversationMessageDto]
    runs: list[ConversationRunDto]
    # False when the shop cannot send to this messenger now: a reply is saved, not delivered.
    channel_connected: bool = False
