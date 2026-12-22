"""Authorized, tenant-scoped read services and labelled operational analytics."""

from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import Customer, Inventory, Order, Product
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.security.policy import (
    operator_scope,
    require_business_access,
    require_customer_access,
    require_owner,
)

FORECAST_HISTORY_DAYS = 60


class QueryService:
    def __init__(self, database: PostgresDatabase, forecast: Any = None) -> None:
        self._database = database
        self._forecast = forecast

    def sales_forecast(
        self, principal: PrincipalContext, horizon: int, target: str
    ) -> dict[str, Any]:
        """The trained model's forecast from the day after the sales history ends, with the
        last 60 days of actual sales for the chart. The demo history ends in the past, so
        the forecast starts there (and says so) instead of refusing a stale history."""
        if not 1 <= horizon <= 14 or target not in {
            "CONFIRMED_ORDER_UNITS",
            "CONFIRMED_ORDER_VALUE",
        }:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid forecast scope")
        with self._database.transaction(principal.business_id) as repository:
            require_owner(principal, repository)
            last = repository.last_confirmed_sale_day()
            rows = (
                repository.forecast_sales_rows(last - timedelta(FORECAST_HISTORY_DAYS - 1), last)
                if last
                else []
            )
        if last is None:
            raise DomainFailure(
                ErrorCode.DEPENDENCY_UNAVAILABLE, "No sales history", detail="NO_SALES_HISTORY"
            )
        service = self._forecast or _default_forecast(self._database)
        from platform_backend.domain.context import AgentRole, ExecutionContext
        from platform_backend.tools.contracts import ForecastSalesInput

        start_of_next_day = datetime.combine(
            last + timedelta(1), time(0, 0), tzinfo=ZoneInfo("Asia/Almaty")
        )
        context = ExecutionContext(
            principal=principal,
            agent_role=AgentRole.ANALYTICS,
            run_id=uuid4(),
            correlation_id=uuid4(),
            policy_version="forecast-view-1",
            deadline=datetime.now(UTC) + timedelta(seconds=60),
        )
        result: dict[str, Any] = service.forecast(
            context,
            ForecastSalesInput(
                as_of=start_of_next_day.astimezone(UTC),
                horizon=horizon,
                granularity="DAY",
                target_definition=target,
            ),
        )
        measure = "quantity" if target == "CONFIRMED_ORDER_UNITS" else "value"
        daily: dict[str, float] = {}
        for row in rows:
            key = row["day"].isoformat()
            daily[key] = daily.get(key, 0.0) + float(row[measure])
        result["history"] = [
            {
                "date": (last - timedelta(i)).isoformat(),
                "actual": round(daily.get((last - timedelta(i)).isoformat(), 0.0), 2),
            }
            for i in reversed(range(FORECAST_HISTORY_DAYS))
        ]
        return result

    def find_products(
        self,
        principal: PrincipalContext,
        query: str,
        limit: int,
        after: tuple[str, UUID] | None = None,
    ) -> list[Product]:
        if not query.strip() or len(query) > 120 or not 1 <= limit <= 50:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid product search")
        with self._database.transaction(principal.business_id) as repository:
            require_business_access(principal, repository)
            found = repository.search_products(query.strip(), limit + 1, after)
            if not found and after is None:
                # A product taken off sale is still named by customers. Showing it (marked
                # discontinued) lets the agent answer "not available" instead of "no such
                # product"; orders refuse inactive products on their own.
                found = repository.search_products(query.strip(), limit + 1, None, active=False)
            return found

    def get_product(self, principal: PrincipalContext, product_id: UUID) -> Product:
        with self._database.transaction(principal.business_id) as repository:
            require_business_access(principal, repository)
            product = repository.get_product(product_id)
            if product is None:
                raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
            return product

    def check_inventory(
        self, principal: PrincipalContext, product_ids: tuple[UUID, ...]
    ) -> list[Inventory]:
        if not product_ids or len(product_ids) > 50 or len(set(product_ids)) != len(product_ids):
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid product list")
        with self._database.transaction(principal.business_id) as repository:
            require_business_access(principal, repository)
            items = []
            for product_id in product_ids:
                if repository.get_product(product_id) is None:
                    raise DomainFailure(ErrorCode.NOT_FOUND, "Product not found")
                inventory = repository.get_inventory(product_id)
                if inventory is None:
                    raise DomainFailure(
                        ErrorCode.DEPENDENCY_UNAVAILABLE, "Inventory is unavailable"
                    )
                items.append(inventory)
            return items

    def find_customer(
        self, principal: PrincipalContext, customer_id: UUID | None
    ) -> Customer | None:
        target = customer_id or principal.customer_id
        if target is None:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Customer reference is required")
        with self._database.transaction(principal.business_id) as repository:
            require_customer_access(principal, repository, target)
            customer = repository.get_customer(target)
            if customer is None:
                return None
            return customer

    def get_order(self, principal: PrincipalContext, order_id: UUID) -> Order:
        with self._database.transaction(principal.business_id) as repository:
            order = repository.get_order(order_id)
            if order is None:
                raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
            require_customer_access(principal, repository, order.customer_id)
            return order

    def attention(self, principal: PrincipalContext) -> dict[str, int]:
        """How many conversations and orders wait for this member of staff."""
        with self._database.transaction(principal.business_id) as repository:
            require_business_access(principal, repository)
            counts = repository.attention_counts(operator_scope(principal))
        return {**counts, "total": counts["conversations"] + counts["orders"]}

    def report(
        self,
        principal: PrincipalContext,
        start: datetime,
        end: datetime,
        granularity: str,
        target: str,
        product_id: UUID | None,
    ) -> dict[str, Any]:
        if (
            start.tzinfo is None
            or end.tzinfo is None
            or start >= end
            or granularity not in {"DAY", "WEEK", "MONTH"}
            or target not in {"CONFIRMED_ORDER_UNITS", "CONFIRMED_ORDER_VALUE"}
        ):
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid report scope")
        with self._database.transaction(principal.business_id) as repository:
            require_owner(principal, repository)
            if product_id is not None and repository.get_product(product_id) is None:
                raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
            profile = repository.get_business_profile() or {}
            start, end = shop_day_bounds(start, end, ZoneInfo(profile.get("timezone") or "UTC"))
            rows = repository.sales_report_rows(start, end, granularity, product_id)
        measure = "units" if target == "CONFIRMED_ORDER_UNITS" else "value"
        series = [
            {
                "period": row["period"].isoformat(),
                "currency": row["currency"],
                "value": str(row[measure]),
            }
            for row in rows
        ]
        # No cross-currency total is invented; every series point carries its currency.
        return {
            "series": series,
            "target_definition": target,
            "included_statuses": ["CONFIRMED"],
            "event_timestamp": "orders.created_at",
            "cutoff": end.isoformat(),
            "as_of": datetime.now(UTC).isoformat(),
            "granularity": granularity,
            "currency_scope": "PER_CURRENCY",
            "product_id": str(product_id) if product_id else None,
        }


def shop_day_bounds(start: datetime, end: datetime, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """A report period is a range of the shop's calendar days, whatever offset the caller wrote.

    The owner asks for "1-7 December" in shop time; a model often sends 2025-12-01T00:00:00Z to
    2025-12-07T23:59:59Z, which for an Almaty shop (UTC+5) drops the morning of the 1st and adds
    the night of the 8th. The calendar dates as written are kept and their bounds are taken in
    the shop's time zone: start at the start of its date, end exclusive at the start of the day
    after its date (or at its date when it is written as a midnight, i.e. already exclusive).
    """
    first = start.date()
    last_exclusive = (
        end.date()
        if end.timetz().replace(tzinfo=None) == time.min
        else end.date() + timedelta(days=1)
    )
    local_start = datetime.combine(first, time.min, zone)
    local_end = datetime.combine(last_exclusive, time.min, zone)
    if local_end <= local_start:
        local_end = local_start + timedelta(days=1)
    return local_start, local_end


def _default_forecast(database: PostgresDatabase) -> Any:
    try:
        import xgboost  # noqa: F401
    except ImportError as exc:
        raise DomainFailure(
            ErrorCode.DEPENDENCY_UNAVAILABLE,
            "Validated forecast model is not ready",
            detail="MODEL_NOT_READY",
        ) from exc
    from platform_backend.forecasting.service import ArtifactForecastService, database_history

    return ArtifactForecastService(database_history(database))
