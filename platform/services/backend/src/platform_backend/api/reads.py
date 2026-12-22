"""Authenticated HTTP adapters over unchanged existing query services."""

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from unicodedata import category
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Request
from fastapi import Query as HttpQuery
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from platform_backend.api.configuration import HttpServices, configured_services
from platform_backend.api.schemas import (
    AttentionDto,
    BusinessProfileDto,
    BusinessRenameDto,
    CatalogCountsDto,
    CatalogItemDto,
    CatalogPageDto,
    ConversationClearResponse,
    ConversationDetailDto,
    ConversationEditMessageRequest,
    ConversationMessageDto,
    ConversationOpenedDto,
    ConversationPageDto,
    ConversationReplyRequest,
    ConversationRunDto,
    ConversationSummaryDto,
    CustomerDto,
    CustomerPageDto,
    CustomerSummaryDto,
    InventoryDto,
    InventoryPageDto,
    OrderDto,
    OrderItemDto,
    OrderPageDto,
    OrderSummaryDto,
    OrderVersionRequest,
    PrincipalDto,
    ProductDto,
    ProductPageDto,
    ProfileNameDto,
    ProfileRenameDto,
    SalesReportDto,
    StaffCreateOrderRequest,
)
from platform_backend.application.staff_conversations import open_customer_conversation
from platform_backend.application.staff_orders import StaffOrderService
from platform_backend.channels.base import ChannelSendError
from platform_backend.channels.events import conversation_events
from platform_backend.channels.wiring import BUILTIN, sender_for_channel, slug_for_channel
from platform_backend.domain.context import PrincipalContext, StaffRole
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import OrderStatus, Product, decimal_4
from platform_backend.repositories.postgres import LOW_STOCK_MAX
from platform_backend.security.policy import (
    operator_scope,
    require_business_access,
    require_customer_access,
)

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
log = logging.getLogger("platform_backend.api.reads")
PROFILE_NAME_MAX = 80

def _wired(state: Any, channel: str) -> bool:
    """True when an endpoint for this channel is wired into app.state (tests, env adapters)."""
    slug = slug_for_channel(state, channel)
    if slug is None:
        return False
    if (getattr(state, "channels", None) or {}).get(slug) is not None:
        return True
    return slug in BUILTIN and getattr(state, BUILTIN[slug][1], None) is not None


def _channel_sender(request: Request, channel: str | None, business_id: UUID | None = None) -> Any:
    """The outbound client for a conversation's channel: the endpoint wired into the app,
    else the account the owner connected in the app, else one built from the environment.
    None when the channel has no adapter (web chat). Raises ValueError when the adapter is
    not configured."""
    if not channel:
        return None
    if business_id is not None and not _wired(request.app.state, channel):
        from platform_backend.channels.accounts import load_account, sender_for

        account = load_account(services(request).database, business_id, channel)
        if account is not None:
            return sender_for(account)
    return sender_for_channel(request.app.state, channel)


def _channel_connected(request: Request, channel: str | None, business_id: UUID) -> bool:
    """Whether a message to this channel can be sent now, by the same lookup sending uses."""
    try:
        return _channel_sender(request, channel, business_id) is not None
    except (ValueError, OSError):
        return False


def services(request: Request) -> HttpServices:
    configured = getattr(request.app.state, "http_services", None)
    if configured is not None:
        return configured  # type: ignore[no-any-return]
    try:
        return configured_services()
    except ValueError as exc:
        raise DomainFailure(
            ErrorCode.DEPENDENCY_UNAVAILABLE, "Integration is not configured"
        ) from exc


def principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    business_id: Annotated[str | None, Header(alias="X-Business-ID")] = None,
) -> PrincipalContext:
    if credentials is None or len(credentials.credentials) > 16_384:
        raise DomainFailure(ErrorCode.UNAUTHENTICATED, "Staff authentication is required")
    if business_id is None:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Selected business scope is required")
    try:
        selected = UUID(business_id)
    except ValueError as exc:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid selected business scope") from exc
    return services(request).identity.resolve(credentials.credentials, selected)


Principal = Annotated[PrincipalContext, Depends(principal)]
Services = Annotated[HttpServices, Depends(services)]


def product_dto(item: Product) -> ProductDto:
    return ProductDto(
        id=item.id,
        sku=item.sku,
        name=item.name,
        unit_price=str(item.price.amount),
        currency=item.price.currency,
        active=item.active,
        version=item.version,
    )


@router.get("/me", response_model=PrincipalDto)
def me(request: Request, scope: Principal, http: Services) -> PrincipalDto:
    credentials = request.headers["authorization"].split(" ", 1)[1]
    claims = http.verifier.verify_access_token(credentials)
    business_name: str | None = None
    display_name: str | None = None
    if scope.staff_role in {StaffRole.OWNER, StaffRole.OPERATOR}:
        with http.database.transaction(scope.business_id) as repository:
            require_business_access(scope, repository)
            business_name = repository.get_business_name()
            display_name = repository.get_staff_display_name(scope.subject_id)
    return PrincipalDto(
        subject=scope.subject_id,
        kind="USER",
        role=scope.staff_role,  # type: ignore[arg-type]
        business_id=scope.business_id,
        business_name=business_name,
        display_name=display_name,
        expires_at=datetime.fromtimestamp(claims["exp"], UTC),
    )


@router.patch("/me", response_model=ProfileNameDto)
def rename_me(
    request: Request, scope: Principal, http: Services, body: ProfileRenameDto
) -> ProfileNameDto:
    """Staff change their own profile name; whose it is comes from the token, never the body."""
    name = " ".join(body.display_name.split())
    if not 1 <= len(name) <= PROFILE_NAME_MAX or any(category(char) == "Cc" for char in name):
        raise DomainFailure(
            ErrorCode.VALIDATION_ERROR, f"Profile name must be 1-{PROFILE_NAME_MAX} characters"
        )
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        saved = repository.set_staff_display_name(
            scope.subject_id, name, scope.actor_scope, UUID(request.state.request_id)
        )
    if saved is None:
        raise DomainFailure(ErrorCode.FORBIDDEN, "Business is not accessible")
    return ProfileNameDto(display_name=saved)


@router.get("/business", response_model=BusinessProfileDto)
def business(scope: Principal, http: Services) -> BusinessProfileDto:
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.get_business_profile()
    if row is None:
        raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
    return BusinessProfileDto(**row)


@router.patch("/business", response_model=BusinessProfileDto)
def rename_business(
    request: Request, scope: Principal, http: Services, body: BusinessRenameDto
) -> BusinessProfileDto:
    """Owners rename their own business. Version-checked, so a stale form never overwrites."""
    if scope.staff_role is not StaffRole.OWNER:
        raise DomainFailure(ErrorCode.FORBIDDEN, "Only the owner can rename the business")
    name = " ".join(body.name.split())
    if not 1 <= len(name) <= 120 or body.version < 1:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Business name must be 1-120 characters")
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.rename_business(
            name, body.version, scope.actor_scope, UUID(request.state.request_id)
        )
    if row is None:
        raise DomainFailure(ErrorCode.STALE_STATE, "The business changed; reload and try again")
    return BusinessProfileDto(**row)


@router.get("/products", response_model=ProductPageDto)
def products(
    scope: Principal,
    http: Services,
    q: Annotated[str, HttpQuery(min_length=1, max_length=120)],
    limit: Annotated[int, HttpQuery(ge=1, le=50)] = 25,
    after_name: Annotated[str | None, HttpQuery(max_length=250)] = None,
    after_id: UUID | None = None,
) -> ProductPageDto:
    if (after_name is None) != (after_id is None):
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Both cursor fields are required")
    after = (after_name, after_id) if after_name is not None and after_id is not None else None
    rows = http.queries.find_products(scope, q, limit, after)
    shown = rows[:limit]
    last = shown[-1] if len(rows) > limit and shown else None
    return ProductPageDto(
        items=[product_dto(item) for item in shown],
        next_name=last.name if last else None,
        next_id=last.id if last else None,
    )


@router.get("/products/{product_id}", response_model=ProductDto)
def product(product_id: UUID, scope: Principal, http: Services) -> ProductDto:
    return product_dto(http.queries.get_product(scope, product_id))


@router.get("/inventory", response_model=InventoryPageDto)
def inventory(
    scope: Principal,
    http: Services,
    product_id: Annotated[list[UUID], HttpQuery(min_length=1, max_length=50)],
) -> InventoryPageDto:
    rows = http.queries.check_inventory(scope, tuple(product_id))
    return InventoryPageDto(
        items=[
            InventoryDto(
                id=item.id,
                product_id=item.product_id,
                available_quantity=str(item.available_qty),
                reserved_quantity=str(item.reserved_qty),
                version=item.version,
                observed_at=item.observed_at,
            )
            for item in rows
        ]
    )


@router.get("/catalog", response_model=CatalogPageDto)
def catalog(
    scope: Principal,
    http: Services,
    q: Annotated[str | None, HttpQuery(max_length=120)] = None,
    stock: Annotated[Literal["low", "out"] | None, HttpQuery()] = None,
    product_id: UUID | None = None,
    limit: Annotated[int, HttpQuery(ge=1, le=100)] = 50,
    offset: Annotated[int, HttpQuery(ge=0, le=1_000_000)] = 0,
) -> CatalogPageDto:
    """Every product with its price and stock, for the staff products screen."""
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        rows = repository.catalog(limit, offset, q, stock.upper() if stock else None, product_id)
        counts = repository.catalog_counts(q, product_id)
    return CatalogPageDto(
        items=[
            CatalogItemDto(
                id=row["id"],
                name=row["name"],
                unit_price=str(row["unit_price"]),
                currency=row["currency"],
                active=row["active"],
                available_quantity=_text(row["available_qty"]),
                reserved_quantity=_text(row["reserved_qty"]),
                observed_at=row["observed_at"],
            )
            for row in rows
        ],
        counts=CatalogCountsDto(**counts),
        low_stock_max=LOW_STOCK_MAX,
    )


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _order_summary(row: dict[str, Any]) -> OrderSummaryDto:
    return OrderSummaryDto(
        id=row["id"],
        customer_id=row["customer_id"],
        customer_name=row.get("customer_name"),
        channel=row.get("channel"),
        external_user_id=row.get("external_user_id"),
        status=OrderStatus(row["status"]),
        currency=row["currency"],
        total_amount=str(row["total_amount"]),
        total_quantity=str(row["total_qty"]),
        reserved_quantity=str(row["reserved_qty"]),
        item_summary=str(row.get("item_summary") or ""),
        version=row["version"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        delivery_reference=row.get("delivery_reference"),
    )


@router.get("/customers", response_model=CustomerPageDto)
def customers(
    scope: Principal,
    http: Services,
    q: Annotated[str | None, HttpQuery(max_length=120)] = None,
    limit: Annotated[int, HttpQuery(ge=1, le=100)] = 50,
    offset: Annotated[int, HttpQuery(ge=0, le=1_000_000)] = 0,
) -> CustomerPageDto:
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        rows = repository.list_customers(limit, q, offset)
        visible = []
        for row in rows:
            try:
                require_customer_access(scope, repository, row["id"])
            except DomainFailure:
                continue
            visible.append(
                CustomerSummaryDto(
                    id=row["id"],
                    display_name=row.get("display_name"),
                    channel=row.get("channel"),
                    external_user_id=row.get("external_user_id"),
                    conversation_count=int(row.get("conversation_count") or 0),
                    order_count=int(row.get("order_count") or 0),
                    version=row["version"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
            )
    return CustomerPageDto(items=visible)


@router.get("/customers/{customer_id}", response_model=CustomerDto)
def customer(customer_id: UUID, scope: Principal, http: Services) -> CustomerDto:
    item = http.queries.find_customer(scope, customer_id)
    if item is None:
        raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
    with http.database.transaction(scope.business_id) as repository:
        identity = repository.get_customer_primary_identity(customer_id)
        conversations_rows = repository.list_customer_conversations(customer_id, 50)
        order_rows = repository.list_orders(50, None, None, customer_id)
        active_products = repository.list_active_products(50)
    return CustomerDto(
        id=item.id,
        display_name=item.display_name,
        version=item.version,
        channel=identity.get("channel") if identity else None,
        external_user_id=identity.get("external_user_id") if identity else None,
        conversations=[_conversation_summary(row) for row in conversations_rows],
        orders=[_order_summary(row) for row in order_rows],
        products=[product_dto(p) for p in active_products],
    )


@router.post("/customers/{customer_id}/conversation", response_model=ConversationOpenedDto)
def open_conversation(
    customer_id: UUID, request: Request, scope: Principal, http: Services
) -> ConversationOpenedDto:
    """The chat where staff write to this customer first; opening it sends nothing."""
    row = open_customer_conversation(
        http.database, scope, customer_id, UUID(request.state.request_id)
    )
    return ConversationOpenedDto(
        id=row["id"],
        customer_id=row["customer_id"],
        channel=row["channel"],
        status=row["status"],
        created=row["created"],
    )


@router.get("/orders", response_model=OrderPageDto)
def orders(
    scope: Principal,
    http: Services,
    q: Annotated[str | None, HttpQuery(max_length=120)] = None,
    status: Annotated[
        Literal["CREATED", "CONFIRMED", "NEEDS_ATTENTION", "CANCELLED"] | None, HttpQuery()
    ] = None,
    limit: Annotated[int, HttpQuery(ge=1, le=100)] = 50,
    offset: Annotated[int, HttpQuery(ge=0, le=1_000_000)] = 0,
) -> OrderPageDto:
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        rows = repository.list_orders(
            limit, status, q, offset=offset, operator_id=operator_scope(scope)
        )
        visible = []
        for row in rows:
            try:
                require_customer_access(scope, repository, row["customer_id"])
            except DomainFailure:
                continue
            visible.append(_order_summary(row))
        active_products = repository.list_active_products(50)
    return OrderPageDto(items=visible, products=[product_dto(p) for p in active_products])


@router.post("/orders", response_model=OrderDto)
def create_order_staff(
    payload: StaffCreateOrderRequest, request: Request, scope: Principal, http: Services
) -> OrderDto:
    if len({line.product_id for line in payload.items}) != len(payload.items):
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Duplicate products are not allowed")
    parsed_lines = [
        (line.product_id, decimal_4(line.quantity, positive=True))
        for line in sorted(payload.items, key=lambda item: item.product_id.hex)
    ]
    order_id = uuid4()
    correlation_id = uuid4()
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        if repository.get_customer(payload.customer_id) is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(scope, repository, payload.customer_id)
        products = []
        for product_id, _qty in parsed_lines:
            prod = repository.get_product(product_id, lock=True)
            if prod is None or not prod.active:
                raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
            products.append(prod)
        currencies = {prod.price.currency for prod in products}
        if len(currencies) != 1:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Mixed currencies are not allowed")
        currency = currencies.pop()
        repository.insert_order(order_id, payload.customer_id, currency)
        line_records: list[tuple[UUID, Product, Any]] = []
        for (_product_id, qty), prod in zip(parsed_lines, products, strict=True):
            item_id = uuid4()
            repository.insert_order_item(item_id, order_id, prod.id, qty, prod.price.amount)
            line_records.append((item_id, prod, qty))
        if payload.reserve_inventory:
            locked_inv = {}
            missing_or_short = False
            for _item_id, prod, qty in line_records:
                inv = repository.get_inventory(prod.id, lock=True)
                if inv is None or inv.available_qty < qty:
                    missing_or_short = True
                else:
                    locked_inv[prod.id] = inv
            if missing_or_short:
                repository.set_order_status(order_id, 1, OrderStatus.NEEDS_ATTENTION)
            else:
                for item_id, prod, qty in line_records:
                    inv = locked_inv[prod.id]
                    if repository.decrement_inventory(prod.id, qty, inv.version) is None:
                        raise DomainFailure(ErrorCode.STALE_STATE, "Inventory version is stale")
                    if not repository.mark_order_item_reserved(item_id, qty):
                        raise DomainFailure(ErrorCode.STALE_STATE, "Order line changed")
                repository.set_order_status(order_id, 1, OrderStatus.CONFIRMED)
        repository.append_audit(
            uuid4(),
            correlation_id,
            scope.actor_scope,
            "STAFF_ORDER_CREATED",
            "order",
            order_id,
            {"customer_id": str(payload.customer_id), "item_count": len(line_records)},
        )
    return _order_dto(request, http, scope, order_id)


def _order_dto(
    request: Request, http: HttpServices, scope: PrincipalContext, order_id: UUID
) -> OrderDto:
    """An order as its page shows it: names for people, stock per line, and the way to the
    customer. IDs stay for links and older clients."""
    item = http.queries.get_order(scope, order_id)
    product_ids = [line.product_id for line in item.items]
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        customer_row = repository.get_customer(item.customer_id)
        identity = repository.get_customer_primary_identity(item.customer_id)
        conversation_id = repository.find_open_customer_conversation(item.customer_id)
        names = repository.product_names(product_ids)
        available = repository.available_quantities(product_ids)
    channel = identity["channel"] if identity else None
    return OrderDto(
        id=item.id,
        customer_id=item.customer_id,
        customer_name=customer_row.display_name if customer_row else None,
        status=item.status,
        currency=item.currency,
        version=item.version,
        created_at=item.created_at,
        delivery_reference=item.delivery_reference,
        items=[
            OrderItemDto(
                id=line.id,
                product_id=line.product_id,
                product_name=names.get(line.product_id),
                quantity=str(line.quantity),
                reserved_quantity=str(line.reserved_qty),
                unit_price=str(line.price.amount),
                version=line.version,
                available_quantity=str(available[line.product_id])
                if line.product_id in available
                else None,
            )
            for line in item.items
        ],
        channel=channel,
        channel_connected=_channel_connected(request, channel, scope.business_id),
        conversation_id=conversation_id,
    )


@router.get("/orders/{order_id}", response_model=OrderDto)
def order(order_id: UUID, request: Request, scope: Principal, http: Services) -> OrderDto:
    return _order_dto(request, http, scope, order_id)


@router.post("/orders/{order_id}/confirm", response_model=OrderDto)
def confirm_order(
    order_id: UUID, body: OrderVersionRequest, request: Request, scope: Principal, http: Services
) -> OrderDto:
    """Reserve the stock and confirm; 409 INSUFFICIENT_INVENTORY when something is short."""
    StaffOrderService(http.database).confirm(
        scope, order_id, body.version, UUID(request.state.request_id)
    )
    return _order_dto(request, http, scope, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderDto)
def cancel_order(
    order_id: UUID, body: OrderVersionRequest, request: Request, scope: Principal, http: Services
) -> OrderDto:
    """Close an order that will not be fulfilled and put its reserved stock back on sale."""
    StaffOrderService(http.database).cancel(
        scope, order_id, body.version, UUID(request.state.request_id)
    )
    return _order_dto(request, http, scope, order_id)


@router.get("/attention", response_model=AttentionDto)
def attention(scope: Principal, http: Services) -> AttentionDto:
    """How much waits for a person: escalated conversations and orders to settle."""
    return AttentionDto(**http.queries.attention(scope))


@router.get("/analytics/sales", response_model=SalesReportDto)
def sales(
    scope: Principal,
    http: Services,
    start: datetime,
    end: datetime,
    granularity: Literal["DAY", "WEEK", "MONTH"] = "DAY",
    target: Literal["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"] = "CONFIRMED_ORDER_UNITS",
    product_id: UUID | None = None,
) -> SalesReportDto:
    return SalesReportDto.model_validate(
        http.queries.report(scope, start, end, granularity, target, product_id)
    )


@router.get("/analytics/forecast")
def sales_forecast(
    scope: Principal,
    http: Services,
    horizon: int = 14,
    target: Literal["CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"] = "CONFIRMED_ORDER_UNITS",
) -> dict[str, Any]:
    return http.queries.sales_forecast(scope, horizon, target)


class OwnerQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    fresh: bool = False


_owner_assistants: dict[int, Any] = {}


def _owner_assistant(http: HttpServices) -> Any:
    """One assistant per service set: the agent, Brain and executor are reused across questions."""
    key = id(http)
    if key not in _owner_assistants:
        from platform_backend.application.owner_assistant import owner_assistant

        _owner_assistants[key] = getattr(http, "owner_assistant", None) or owner_assistant(
            http.database
        )
    return _owner_assistants[key]


@router.post("/analytics/ask")
async def ask_analytics(payload: OwnerQuestion, scope: Principal, http: Services) -> dict[str, Any]:
    """The owner asks the Analytics agent; it answers with get_sales_report / forecast_sales."""
    assistant = _owner_assistant(http)
    answer = await asyncio.to_thread(
        lambda: assistant.ask(scope, payload.question, fresh=payload.fresh)
    )
    return answer.as_dict()  # type: ignore[no-any-return]


@router.get("/analytics/breakdown")
def sales_breakdown(
    scope: Principal,
    http: Services,
    start: datetime,
    end: datetime,
    limit: Annotated[int, HttpQuery(ge=1, le=50)] = 10,
) -> dict[str, Any]:
    """Orders and average check for a period, plus the best-selling models by revenue."""
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        data = repository.sales_breakdown(start, end, limit)
    orders = int(data["orders"])
    value = data["value"]
    return {
        "orders": orders,
        "value": str(value),
        "average_check": str(round(value / orders, 4)) if orders else None,
        "top_models": [
            {"name": row["model"], "units": str(row["units"]), "value": str(row["value"])}
            for row in data["top_models"]
        ],
    }


def _conversation_summary(row: dict[str, object]) -> ConversationSummaryDto:
    return ConversationSummaryDto(
        id=row["id"],  # type: ignore[arg-type]
        customer_id=row["customer_id"],  # type: ignore[arg-type]
        customer_name=row.get("customer_name"),  # type: ignore[arg-type]
        channel=row.get("channel"),  # type: ignore[arg-type]
        status=row["status"],  # type: ignore[arg-type]
        last_message=row.get("last_body"),  # type: ignore[arg-type]
        last_direction=row.get("last_direction"),  # type: ignore[arg-type]
        last_at=row.get("last_at"),  # type: ignore[arg-type]
        run_status=row.get("run_status"),  # type: ignore[arg-type]
        active_agent=row.get("active_agent"),  # type: ignore[arg-type]
        outcome=row.get("reason_code"),  # type: ignore[arg-type]
        version=row["version"],  # type: ignore[arg-type]
        updated_at=row["updated_at"],  # type: ignore[arg-type]
    )


@router.get("/conversations", response_model=ConversationPageDto)
def conversations(
    scope: Principal,
    http: Services,
    status: Annotated[Literal["OPEN", "ESCALATED", "CLOSED"] | None, HttpQuery()] = None,
    limit: Annotated[int, HttpQuery(ge=1, le=100)] = 50,
) -> ConversationPageDto:
    """Customer conversations the staff member may see; operators only see assigned customers."""
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        rows = repository.list_conversations(limit, status, operator_scope(scope))
        visible = []
        for row in rows:
            try:
                require_customer_access(scope, repository, row["customer_id"])
            except DomainFailure:
                continue
            visible.append(_conversation_summary(row))
    return ConversationPageDto(items=visible)


@router.get("/conversations/stream")
async def stream_conversations(
    request: Request,
    scope: Principal,
    http: Services,
) -> StreamingResponse:
    """Real-time SSE stream notifying the staff inbox immediately on new messages."""
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)

    async def event_stream() -> AsyncIterator[str]:
        yield "event: connected\ndata: {}\n\n"
        async with conversation_events.subscribe(scope.business_id) as queue:
            while not await request.is_disconnected():
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"event: conversation_updated\ndata: {payload}\n\n"
                except TimeoutError:
                    yield ": ping\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailDto)
def conversation(
    conversation_id: UUID, request: Request, scope: Principal, http: Services
) -> ConversationDetailDto:
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.get_conversation_detail(conversation_id)
        if row is None or row["customer_id"] is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(scope, repository, row["customer_id"])
        messages = repository.list_conversation_messages(conversation_id, 200)
        runs = repository.list_conversation_runs(conversation_id, 50)
        latest = runs[0] if runs else None
        summary = _conversation_summary(
            {
                **row,
                "last_body": messages[-1]["body"] if messages else None,
                "last_direction": messages[-1]["direction"] if messages else None,
                "last_at": messages[-1]["created_at"] if messages else None,
                "run_status": latest["status"] if latest else None,
                "active_agent": latest["active_agent"] if latest else None,
                "reason_code": latest["reason_code"] if latest else None,
            }
        )
    return ConversationDetailDto(
        channel_connected=_channel_connected(request, row.get("channel"), scope.business_id),
        conversation=summary,
        messages=[
            ConversationMessageDto(
                id=item["id"],
                direction=item["direction"],
                body=item["body"],
                status=item["status"],
                created_at=item["created_at"],
                edited=bool(item.get("edited", False)),
            )
            for item in messages
        ],
        runs=[
            ConversationRunDto(
                id=item["id"],
                status=item["status"],
                active_agent=item["active_agent"],
                agents=_run_agents(item),
                outcome=item["reason_code"],
                handoff_count=item["handoff_count"],
                mode=item["mode"],
                routing_confidence=item["routing_confidence"],
                created_at=item["created_at"],
            )
            for item in runs
        ],
    )


@router.post("/conversations/{conversation_id}/messages", response_model=ConversationMessageDto)
def reply_to_conversation(
    conversation_id: UUID,
    payload: ConversationReplyRequest,
    request: Request,
    scope: Principal,
    http: Services,
) -> ConversationMessageDto:
    text = payload.body.strip()
    if not text:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Message body is required")
    message_id = uuid4()
    correlation_id = uuid4()
    created_at = datetime.now(UTC)
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.get_conversation_detail(conversation_id)
        if row is None or row["customer_id"] is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(scope, repository, row["customer_id"])
        repository.insert_message(
            message_id,
            conversation_id,
            None,
            None,
            "OUTBOUND",
            text,
            "PENDING_DELIVERY",
            correlation_id,
        )
        if row["status"] == "ESCALATED":
            repository.set_conversation_status(conversation_id, "OPEN")
        repository.append_audit(
            uuid4(),
            correlation_id,
            scope.actor_scope,
            "STAFF_MESSAGE_SENT",
            "conversation",
            conversation_id,
            {"message_id": str(message_id)},
        )

    final_status = "PENDING_DELIVERY"
    channel = row.get("channel")
    if row.get("external_user_id"):
        try:
            sender = _channel_sender(request, channel, scope.business_id)
            if sender is not None:
                provider_message_id = sender.send_text(str(row["external_user_id"]), text)
                if getattr(sender, "confirms_delivery", False):
                    final_status = "DELIVERED"
                with http.database.transaction(scope.business_id) as repository:
                    repository.update_message_status(
                        message_id, final_status, provider_message_id
                    )
        except (ChannelSendError, ValueError, OSError):
            final_status = "FAILED"
            with http.database.transaction(scope.business_id) as repository:
                repository.update_message_status(message_id, "FAILED")

    conversation_events.publish(scope.business_id, conversation_id, "outbound")
    return ConversationMessageDto(
        id=message_id,
        direction="OUTBOUND",
        body=text,
        status=final_status,
        created_at=created_at,
        edited=False,
    )


@router.patch(
    "/conversations/{conversation_id}/messages/{message_id}",
    response_model=ConversationMessageDto,
)
def edit_conversation_message(
    conversation_id: UUID,
    message_id: UUID,
    payload: ConversationEditMessageRequest,
    request: Request,
    scope: Principal,
    http: Services,
) -> ConversationMessageDto:
    text = payload.body.strip()
    if not text:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Message body is required")
    correlation_id = uuid4()
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.get_conversation_detail(conversation_id)
        if row is None or row["customer_id"] is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(scope, repository, row["customer_id"])
        existing = repository.get_conversation_message(conversation_id, message_id)
        if existing is None:
            raise DomainFailure(ErrorCode.NOT_FOUND, "Message not found")
        if existing["direction"] != "OUTBOUND":
            raise DomainFailure(
                ErrorCode.VALIDATION_ERROR, "Only outbound messages can be edited"
            )
        updated = repository.update_message_body(conversation_id, message_id, text)
        if updated is None:
            raise DomainFailure(ErrorCode.NOT_FOUND, "Message not found")
        repository.append_audit(
            uuid4(),
            correlation_id,
            scope.actor_scope,
            "STAFF_MESSAGE_EDITED",
            "message",
            message_id,
            {
                "conversation_id": str(conversation_id),
                "old_body": existing["body"],
                "new_body": text,
            },
        )

    channel = row.get("channel")
    if (
        payload.notify_whatsapp
        and row.get("external_user_id")
        and existing.get("provider_message_id")
    ):
        provider_message_id = str(existing["provider_message_id"])
        try:
            sender = _channel_sender(request, channel, scope.business_id)
            if sender is None:
                raise LookupError(channel)
            edit_in_place = getattr(sender, "edit_text", None)
            if edit_in_place is not None:
                # Telegram lets a bot rewrite its own message in the customer's chat.
                try:
                    edit_in_place(provider_message_id, text)
                except ChannelSendError:
                    sender.send_text(
                        str(row["external_user_id"]),
                        f"✏️ Исправлено: {text}",
                        reply_to_message_id=provider_message_id,
                    )
            else:
                # WhatsApp and Instagram cannot edit a sent business message; send a
                # correction, quoting the original where the messenger supports it.
                sender.send_text(
                    str(row["external_user_id"]),
                    f"✏️ Исправлено: {text}",
                    reply_to_message_id=provider_message_id,
                )
        except LookupError:
            pass  # No adapter for this channel (web chat): nothing to notify.
        except (ChannelSendError, ValueError, OSError):
            log.warning("Failed to deliver edited message %s via %s", message_id, channel)

    conversation_events.publish(scope.business_id, conversation_id, "edited")
    return ConversationMessageDto(
        id=updated["id"],
        direction=updated["direction"],
        body=updated["body"],
        status=updated["status"],
        created_at=updated["created_at"],
        edited=True,
    )


@router.delete(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationClearResponse,
)
def clear_conversation_history(
    conversation_id: UUID,
    scope: Principal,
    http: Services,
) -> ConversationClearResponse:
    """Audit-safe history clear: hides prior messages/runs without violating audit integrity."""
    correlation_id = uuid4()
    with http.database.transaction(scope.business_id) as repository:
        require_business_access(scope, repository)
        row = repository.get_conversation_detail(conversation_id)
        if row is None or row["customer_id"] is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(scope, repository, row["customer_id"])
        if row["status"] == "ESCALATED":
            repository.set_conversation_status(conversation_id, "OPEN")
        repository.append_audit(
            uuid4(),
            correlation_id,
            scope.actor_scope,
            "STAFF_CONVERSATION_CLEARED",
            "conversation",
            conversation_id,
            {"previous_status": row["status"]},
        )

    conversation_events.publish(scope.business_id, conversation_id, "cleared")
    return ConversationClearResponse(cleared=True)


_AGENT_ROLES = ("Consultant", "Support", "Analytics")


def _run_agents(item: dict[str, Any]) -> list[Any]:
    """Agents of a run: the split list in the metadata, else the active agent."""
    metadata = item.get("execution_metadata") or {}
    listed = [
        entry.get("role")
        for entry in metadata.get("agents") or []
        if isinstance(entry, dict) and entry.get("role") in _AGENT_ROLES
    ]
    if listed:
        return listed
    return [item["active_agent"]] if item.get("active_agent") in _AGENT_ROLES else []
