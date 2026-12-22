"""Staff settle an existing order: confirm it with a reservation, or cancel it."""

from decimal import Decimal
from uuid import UUID, uuid4

from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import Inventory, Order, OrderStatus
from platform_backend.repositories.postgres import PostgresDatabase, PostgresRepository
from platform_backend.security.policy import require_business_access, require_customer_access

# A confirmed order is a sale (reports count it) and a cancelled one has given its stock
# back, so neither is settled again from here.
OPEN_STATUSES = frozenset({OrderStatus.CREATED, OrderStatus.NEEDS_ATTENTION})


class StaffOrderService:
    def __init__(self, database: PostgresDatabase) -> None:
        self._database = database

    def confirm(
        self, principal: PrincipalContext, order_id: UUID, expected_version: int, request_id: UUID
    ) -> None:
        """Reserve whatever is not reserved yet and mark the order CONFIRMED, all or nothing.

        A shortage leaves the order and the stock as they were; only the attempt is audited.
        """
        shortage = False
        with self._database.transaction(principal.business_id) as repository:
            order = self._open_order(principal, repository, order_id, expected_version)
            # Lines come ordered by product, so two orders lock the same rows in one order.
            missing = [
                (item, item.quantity - item.reserved_qty)
                for item in order.items
                if item.quantity > item.reserved_qty
            ]
            locked: dict[UUID, Inventory] = {}
            short: list[str] = []
            for item, quantity in missing:
                inventory = repository.get_inventory(item.product_id, lock=True)
                if inventory is None or inventory.available_qty < quantity:
                    short.append(str(item.product_id))
                else:
                    locked[item.product_id] = inventory
            detail: dict[str, object] = {"version_before": order.version}
            if short:
                shortage = True
                event = "STAFF_ORDER_CONFIRM_REJECTED"
                detail |= {"error_code": "INSUFFICIENT_INVENTORY", "products": short}
            else:
                for item, quantity in missing:
                    version = locked[item.product_id].version
                    if repository.decrement_inventory(item.product_id, quantity, version) is None:
                        raise DomainFailure(ErrorCode.STALE_STATE, "Inventory version is stale")
                    if not repository.set_order_item_reserved(item.id, item.version, item.quantity):
                        raise DomainFailure(ErrorCode.STALE_STATE, "Order line changed")
                event = "STAFF_ORDER_CONFIRMED"
                detail["version_after"] = self._set_status(repository, order, OrderStatus.CONFIRMED)
            repository.append_audit(
                uuid4(), request_id, principal.actor_scope, event, "order", order_id, detail
            )
        if shortage:
            raise DomainFailure(
                ErrorCode.INSUFFICIENT_INVENTORY, "Not enough stock to reserve this order"
            )

    def cancel(
        self, principal: PrincipalContext, order_id: UUID, expected_version: int, request_id: UUID
    ) -> None:
        """Mark the order CANCELLED and put any stock reserved for it back on sale."""
        with self._database.transaction(principal.business_id) as repository:
            order = self._open_order(principal, repository, order_id, expected_version)
            for item in order.items:
                if item.reserved_qty == 0:
                    continue
                if not repository.release_inventory(item.product_id, item.reserved_qty):
                    raise DomainFailure(ErrorCode.CONFLICT, "Reserved stock does not match")
                if not repository.set_order_item_reserved(item.id, item.version, Decimal(0)):
                    raise DomainFailure(ErrorCode.STALE_STATE, "Order line changed")
            repository.append_audit(
                uuid4(),
                request_id,
                principal.actor_scope,
                "STAFF_ORDER_CANCELLED",
                "order",
                order_id,
                {
                    "status_before": order.status.value,
                    "version_before": order.version,
                    "version_after": self._set_status(repository, order, OrderStatus.CANCELLED),
                },
            )

    @staticmethod
    def _open_order(
        principal: PrincipalContext,
        repository: PostgresRepository,
        order_id: UUID,
        expected_version: int,
    ) -> Order:
        require_business_access(principal, repository)
        order = repository.get_order(order_id, lock=True)
        if order is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        require_customer_access(principal, repository, order.customer_id)
        if order.version != expected_version:
            raise DomainFailure(ErrorCode.STALE_STATE, "The order changed; reload and try again")
        if order.status not in OPEN_STATUSES or not order.items:
            raise DomainFailure(ErrorCode.POLICY_REJECTED, "The order is already settled")
        return order

    @staticmethod
    def _set_status(repository: PostgresRepository, order: Order, status: OrderStatus) -> int:
        version = repository.set_order_status(order.id, order.version, status)
        if version is None:
            raise DomainFailure(ErrorCode.STALE_STATE, "The order changed; reload and try again")
        return version
