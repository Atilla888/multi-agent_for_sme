"""Idempotent 1C → platform sync, run as the business owner under row-level security.

* Every write goes through ``PostgresDatabase.transaction(business_id)`` (runtime role,
  RLS bound to one business) after ``require_owner`` — the same gate as owner analytics.
* Each record is keyed by its 1C id in ``external_refs``. A re-run whose mapped content
  hash is unchanged writes nothing; a changed record is updated with an optimistic
  ``version`` check. A row edited on the platform since the last sync is still updated
  (1C is the master for imported data) and counted as ``local_edits_overwritten``.
* The whole package is parsed and mapped before the first write, so a malformed file
  changes nothing. Writes are committed in batches; a failed batch rolls back alone and
  the run is marked FAILED — re-running is safe because of the external ids.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID, uuid4

import psycopg

from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import OrderStatus
from platform_backend.integrations.onec.commerceml import write_orders
from platform_backend.integrations.onec.config import ConnectionSettings
from platform_backend.integrations.onec.mapping import (
    MappingOptions,
    PlannedCustomer,
    PlannedOrder,
    PlannedProduct,
    PlannedStock,
    SyncPlan,
    fingerprint,
    plan_sync,
)
from platform_backend.integrations.onec.models import OneCError, OneCSnapshot
from platform_backend.integrations.onec.repository import OneCRepository
from platform_backend.repositories.postgres import PostgresDatabase, PostgresRepository
from platform_backend.security.policy import require_owner

log = logging.getLogger("platform_backend.integrations.onec")
T = TypeVar("T")
MAX_WARNINGS = 100


def _chunks(items: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


@dataclass
class EntityCounts:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: int = 0
    local_edits_overwritten: int = 0


@dataclass
class SyncReport:
    products: EntityCounts = field(default_factory=EntityCounts)
    inventory: EntityCounts = field(default_factory=EntityCounts)
    customers: EntityCounts = field(default_factory=EntityCounts)
    orders: EntityCounts = field(default_factory=EntityCounts)
    skipped_source_records: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_counts(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            name: vars(getattr(self, name)).copy()
            for name in ("products", "inventory", "customers", "orders")
        }
        result["skipped_source_records"] = self.skipped_source_records
        return result

    @property
    def partial(self) -> bool:
        entities = (self.products, self.inventory, self.customers, self.orders)
        return self.skipped_source_records > 0 or any(item.skipped for item in entities)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


class OneCSyncService:
    def __init__(
        self, database: PostgresDatabase, *, batch_size: int = 500, stale_minutes: int = 120
    ) -> None:
        self._database = database
        self._batch_size = batch_size
        self._stale_minutes = stale_minutes

    # ------------------------------------------------------------------ helpers

    @contextmanager
    def _owner(self, principal: PrincipalContext) -> Iterator[PostgresRepository]:
        with self._database.transaction(principal.business_id) as repository:
            require_owner(principal, repository)
            yield repository

    # ------------------------------------------------------------------ runs

    def start_run(self, principal: PrincipalContext, transport: str) -> UUID:
        run_id = uuid4()
        try:
            with self._owner(principal) as repository:
                store = repository.onec
                store.expire_stale_runs(self._stale_minutes)
                if store.running_run() is not None:
                    raise DomainFailure(ErrorCode.CONFLICT, "A 1C import is already running")
                store.insert_run(run_id, transport, principal.actor_scope)
        except psycopg.errors.UniqueViolation as exc:
            raise DomainFailure(ErrorCode.CONFLICT, "A 1C import is already running") from exc
        return run_id

    def execute(
        self,
        principal: PrincipalContext,
        run_id: UUID,
        load: Callable[[], OneCSnapshot],
        options: MappingOptions,
    ) -> dict[str, Any]:
        report = SyncReport()
        status, error_code, error_message = "SUCCEEDED", None, None
        try:
            snapshot = load()
            plan = plan_sync(snapshot, options)
            report.skipped_source_records = plan.skipped
            report.warnings.extend(plan.warnings)
            self._apply(principal, plan, report)
            status = "PARTIAL" if report.partial else "SUCCEEDED"
        except OneCError as exc:
            status, error_code, error_message = "FAILED", "INVALID_SOURCE", str(exc)[:500]
        except DomainFailure as exc:
            status, error_code, error_message = "FAILED", exc.code.value, exc.safe_message
        except Exception:  # noqa: BLE001  # recorded on the run; details stay in server logs
            log.exception("1C sync %s stopped unexpectedly", run_id)
            status, error_code = "FAILED", "INTERNAL"
            error_message = "The import stopped unexpectedly; nothing after the last batch"
        warnings = [w[:300] for w in report.warnings[:MAX_WARNINGS]]
        with self._owner(principal) as repository:
            repository.onec.finish_run(
                run_id, status, report.as_counts(), warnings, error_code, error_message
            )
            repository.append_audit(
                uuid4(),
                uuid4(),
                principal.actor_scope,
                "ONEC_SYNC_FINISHED",
                "integration_sync_run",
                run_id,
                {"status": status, "error_code": error_code, "counts": report.as_counts()},
            )
            row = repository.onec.run(run_id)
        if row is None:
            raise DomainFailure(ErrorCode.NOT_FOUND, "Sync run not found")
        return row

    def import_snapshot(
        self,
        principal: PrincipalContext,
        transport: str,
        load: Callable[[], OneCSnapshot],
        options: MappingOptions,
    ) -> dict[str, Any]:
        return self.execute(principal, self.start_run(principal, transport), load, options)

    def get_run(self, principal: PrincipalContext, run_id: UUID) -> dict[str, Any]:
        with self._owner(principal) as repository:
            row = repository.onec.run(run_id)
        if row is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        return row

    def list_runs(self, principal: PrincipalContext, limit: int) -> list[dict[str, Any]]:
        with self._owner(principal) as repository:
            return repository.onec.runs(limit)

    # ------------------------------------------------------------------ connection

    def get_connection(self, principal: PrincipalContext) -> tuple[ConnectionSettings, int] | None:
        with self._owner(principal) as repository:
            row = repository.onec.connection_settings()
        if row is None:
            return None
        settings = ConnectionSettings.model_validate(
            {
                **row["settings"],
                "transport": row["transport"],
                "base_url": row["base_url"],
                "username": row["username"],
                "secret_reference": row["secret_reference"],
                "enabled": row["enabled"],
            }
        )
        return settings, int(row["version"])

    def save_connection(
        self,
        principal: PrincipalContext,
        settings: ConnectionSettings,
        expected_version: int | None,
    ) -> int:
        """Version-checked: a stale form never overwrites newer settings."""
        with self._owner(principal) as repository:
            version = repository.onec.save_connection_settings(
                expected_version,
                uuid4(),
                settings.transport,
                settings.base_url,
                settings.username,
                settings.secret_reference,
                settings.stored_settings(),
                settings.enabled,
            )
            if version is None:
                raise DomainFailure(
                    ErrorCode.STALE_STATE, "The 1C settings changed; reload and try again"
                )
            repository.append_audit(
                uuid4(),
                uuid4(),
                principal.actor_scope,
                "ONEC_CONNECTION_SAVED",
                "erp_connection",
                None,
                {"transport": settings.transport, "version": version},
            )
        return version

    # ------------------------------------------------------------------ apply

    def _apply(self, principal: PrincipalContext, plan: SyncPlan, report: SyncReport) -> None:
        for batch in _chunks(plan.products, self._batch_size):
            with self._owner(principal) as repository:
                self._products(repository.onec, batch, report)
        for stock_batch in _chunks(plan.stock, self._batch_size):
            with self._owner(principal) as repository:
                self._stock(repository.onec, stock_batch, report)
        for customer_batch in _chunks(plan.customers, self._batch_size):
            with self._owner(principal) as repository:
                self._customers(repository.onec, customer_batch, report)
        for order_batch in _chunks(plan.orders, self._batch_size):
            with self._owner(principal) as repository:
                self._orders(repository.onec, order_batch, report)

    @staticmethod
    def _stale(entity: str) -> DomainFailure:
        return DomainFailure(ErrorCode.STALE_STATE, f"A {entity} changed during the import")

    def _free_sku(self, store: OneCRepository, sku: str, key: str, own_id: UUID | None) -> str:
        candidate = sku
        for attempt in range(3):
            holder = store.product_by_sku(candidate)
            if holder is None or holder["id"] == own_id:
                return candidate
            suffix = key.replace("#", "")[: 8 * (attempt + 1)]
            candidate = f"{sku}~{suffix}"
        return f"{sku}~{key}"

    def _products(
        self, store: OneCRepository, batch: Sequence[PlannedProduct], report: SyncReport
    ) -> None:
        counts = report.products
        refs = store.refs("PRODUCT", [item.key for item in batch])
        for item in batch:
            ref = refs.get(item.key)
            digest = item.content_hash
            if ref is not None and (
                ref["content_hash"] == digest or item.auto_created or ref["origin"] == "PLATFORM"
            ):
                counts.unchanged += 1  # platform-owned products are never overwritten
                continue
            row = store.product(ref["entity_id"]) if ref is not None else None
            if row is None and ref is None:
                # Adopt a product the shop already entered by hand with the same SKU.
                by_sku = store.product_by_sku(item.sku)
                if by_sku is not None and store.ref_for_entity("PRODUCT", by_sku["id"]) is None:
                    row = by_sku
                    if item.auto_created:
                        # Seen only in a document line: link it, never rewrite it.
                        store.save_ref(
                            uuid4(),
                            "PRODUCT",
                            item.key,
                            row["id"],
                            content_hash=None,
                            entity_version=row["version"],
                            metadata={"adopted_by_sku": True},
                        )
                        counts.unchanged += 1
                        continue
            price = item.price if item.price is not None else (row["unit_price"] if row else 0)
            currency = item.currency or (row["currency"] if row else "KZT")
            active = item.active if item.active is not None else bool(row and row["active"])
            if row is None:
                product_id = uuid4()
                sku = self._free_sku(store, item.sku, item.key, None)
                version = store.insert_product(
                    product_id, sku, item.name, Decimal(price), currency, active
                )
                counts.created += 1
            else:
                product_id = row["id"]
                sku = self._free_sku(store, item.sku, item.key, product_id)
                same = (
                    row["sku"] == sku
                    and row["name"] == item.name
                    and Decimal(row["unit_price"]) == Decimal(price)
                    and row["currency"] == currency
                    and row["active"] == active
                )
                if same:
                    version = row["version"]
                    counts.unchanged += 1
                else:
                    if ref is not None and ref["entity_version"] not in (None, row["version"]):
                        counts.local_edits_overwritten += 1
                    new_version = store.update_product(
                        product_id,
                        row["version"],
                        sku,
                        item.name,
                        Decimal(price),
                        currency,
                        active,
                    )
                    if new_version is None:
                        raise self._stale("product")
                    version = new_version
                    counts.updated += 1
            store.save_ref(
                ref["id"] if ref else uuid4(),
                "PRODUCT",
                item.key,
                product_id,
                content_hash=digest,
                entity_version=version,
                metadata={"unit": item.unit, "auto_created": item.auto_created},
            )

    def _product_ids(self, store: OneCRepository, keys: Sequence[str]) -> dict[str, UUID]:
        return {key: ref["entity_id"] for key, ref in store.refs("PRODUCT", keys).items()}

    def _stock(
        self, store: OneCRepository, batch: Sequence[PlannedStock], report: SyncReport
    ) -> None:
        counts = report.inventory
        products = self._product_ids(store, [item.key for item in batch])
        refs = store.refs("INVENTORY", [item.key for item in batch])
        for item in batch:
            product_id = products.get(item.key)
            if product_id is None:
                counts.skipped += 1
                report.warn(f"Stock for {item.key}: product was not imported; skipped")
                continue
            ref = refs.get(item.key)
            if ref is not None and ref["content_hash"] == item.content_hash:
                counts.unchanged += 1
                continue
            row = store.inventory(product_id)
            if row is None:
                inventory_id = uuid4()
                version = store.insert_inventory(inventory_id, product_id, item.quantity)
                counts.created += 1
            else:
                inventory_id = row["id"]
                # Platform reservations are not in 1C yet: keep them out of the free stock.
                available = max(item.quantity - Decimal(row["reserved_qty"]), Decimal(0))
                if Decimal(row["available_qty"]) == available:
                    version = row["version"]
                    counts.unchanged += 1
                else:
                    new_version = store.update_inventory(inventory_id, row["version"], available)
                    if new_version is None:
                        raise self._stale("stock record")
                    version = new_version
                    counts.updated += 1
            store.save_ref(
                ref["id"] if ref else uuid4(),
                "INVENTORY",
                item.key,
                inventory_id,
                content_hash=item.content_hash,
                entity_version=version,
                metadata={"quantity_in_1c": str(item.quantity)},
            )

    def _customers(
        self, store: OneCRepository, batch: Sequence[PlannedCustomer], report: SyncReport
    ) -> None:
        counts = report.customers
        refs = store.refs("CUSTOMER", [item.key for item in batch])
        for item in batch:
            ref = refs.get(item.key)
            if ref is not None and (
                ref["content_hash"] == item.content_hash or ref["origin"] == "PLATFORM"
            ):
                counts.unchanged += 1
                continue
            row = store.customer(ref["entity_id"]) if ref is not None else None
            if row is None:
                customer_id = uuid4()
                version = store.insert_customer(
                    customer_id, item.display_name, item.contact_reference
                )
                counts.created += 1
            else:
                customer_id = row["id"]
                if (row["display_name"], row["contact_reference"]) == (
                    item.display_name,
                    item.contact_reference,
                ):
                    version = row["version"]
                    counts.unchanged += 1
                else:
                    if ref is not None and ref["entity_version"] not in (None, row["version"]):
                        counts.local_edits_overwritten += 1
                    new_version = store.update_customer(
                        customer_id, row["version"], item.display_name, item.contact_reference
                    )
                    if new_version is None:
                        raise self._stale("customer")
                    version = new_version
                    counts.updated += 1
            store.save_ref(
                ref["id"] if ref else uuid4(),
                "CUSTOMER",
                item.key,
                customer_id,
                content_hash=item.content_hash,
                entity_version=version,
            )

    def _orders(
        self, store: OneCRepository, batch: Sequence[PlannedOrder], report: SyncReport
    ) -> None:
        counts = report.orders
        refs = store.refs("ORDER", [item.key for item in batch])
        products = self._product_ids(
            store, sorted({line.product_key for item in batch for line in item.lines})
        )
        customers = {
            key: ref["entity_id"]
            for key, ref in store.refs(
                "CUSTOMER", sorted({item.customer_key for item in batch})
            ).items()
        }
        for item in batch:
            ref = refs.get(item.key)
            digest = item.content_hash
            label = item.number or item.key
            if ref is not None and ref["origin"] == "PLATFORM":
                self._platform_order_status(store, ref, item, report)
                continue
            if ref is not None and ref["content_hash"] == digest:
                counts.unchanged += 1
                continue
            customer_id = customers.get(item.customer_key)
            missing = [line.product_key for line in item.lines if line.product_key not in products]
            if customer_id is None or missing:
                counts.skipped += 1
                report.warn(f"Document {label}: unknown customer or products; skipped")
                continue
            row = store.order(ref["entity_id"]) if ref is not None else None
            if row is None:
                order_id = uuid4()
                version = store.insert_order(
                    order_id, customer_id, item.status.value, item.currency, item.local_time
                )
                for line in item.lines:
                    store.insert_order_item(
                        uuid4(),
                        order_id,
                        products[line.product_key],
                        line.quantity,
                        line.unit_price,
                    )
                counts.created += 1
            else:
                order_id = row["id"]
                if ref is not None and ref["entity_version"] not in (None, row["version"]):
                    counts.local_edits_overwritten += 1
                new_version = store.update_order(
                    order_id,
                    row["version"],
                    customer_id,
                    item.status.value,
                    item.currency,
                    item.local_time,
                )
                if new_version is None:
                    raise self._stale("order")
                version = new_version
                self._replace_lines(store, order_id, item, products)
                counts.updated += 1
            store.save_ref(
                ref["id"] if ref else uuid4(),
                "ORDER",
                item.key,
                order_id,
                content_hash=digest,
                entity_version=version,
                metadata={"number": item.number},
            )

    def _replace_lines(
        self,
        store: OneCRepository,
        order_id: UUID,
        item: PlannedOrder,
        products: dict[str, UUID],
    ) -> None:
        current = {row["product_id"]: row for row in store.order_items(order_id)}
        wanted = {products[line.product_key]: line for line in item.lines}
        for product_id, existing in current.items():
            if product_id not in wanted and not store.delete_order_item(
                existing["id"], existing["version"]
            ):
                raise self._stale("order line")
        for product_id, line in wanted.items():
            row = current.get(product_id)
            if row is None:
                store.insert_order_item(
                    uuid4(), order_id, product_id, line.quantity, line.unit_price
                )
            elif (Decimal(row["quantity"]), Decimal(row["unit_price"])) != (
                line.quantity,
                line.unit_price,
            ) and not store.update_order_item(
                row["id"], row["version"], line.quantity, line.unit_price
            ):
                raise self._stale("order line")

    def _platform_order_status(
        self,
        store: OneCRepository,
        ref: dict[str, Any],
        item: PlannedOrder,
        report: SyncReport,
    ) -> None:
        """An order the platform exported to 1C came back: take only its status from 1C,
        never its lines (they may hold platform reservations)."""
        counts = report.orders
        row = store.order(ref["entity_id"])
        if row is not None and row["status"] == OrderStatus.CANCELLED.value:
            # Staff cancelled it here and its stock is back on sale, so 1C cannot revive it.
            counts.unchanged += 1
            if item.status is OrderStatus.CONFIRMED:
                report.warn(f"Order {item.number or item.key}: cancelled on the platform")
            return
        if row is None or row["status"] == item.status.value:
            counts.unchanged += 1
            return
        if store.set_order_status(row["id"], row["version"], item.status.value) is None:
            raise self._stale("order")
        counts.updated += 1

    # ------------------------------------------------------------------ export

    def export_orders(
        self,
        principal: PrincipalContext,
        *,
        mark_exported: bool = True,
        include_already_exported: bool = False,
        limit: int = 500,
    ) -> tuple[bytes, int]:
        """Confirmed platform orders (not ones imported from 1C) as a CommerceML document
        file for 1C. With ``mark_exported``, unchanged orders are not exported twice."""
        documents: list[dict[str, Any]] = []
        with self._owner(principal) as repository:
            store = repository.onec
            for order in store.confirmed_platform_orders(limit):
                lines = store.export_lines(order["id"])
                payload = [
                    (str(line["product_id"]), str(line["quantity"]), str(line["unit_price"]))
                    for line in lines
                ]
                digest = fingerprint({"version": order["version"], "lines": payload})
                exported = store.ref_for_entity("ORDER", order["id"])
                if (
                    exported is not None
                    and exported["content_hash"] == digest
                    and (not include_already_exported)
                ):
                    continue
                customer_ref = store.ref_for_entity("CUSTOMER", order["customer_id"])
                total = sum(
                    (Decimal(line["quantity"]) * Decimal(line["unit_price"]) for line in lines),
                    Decimal(0),
                )
                documents.append(
                    {
                        "id": str(order["id"]),
                        "number": "SME-" + order["id"].hex[:8].upper(),
                        "created_local": order["created_local"],
                        "currency": order["currency"],
                        "total": f"{total:.2f}",
                        "customer": {
                            "id": customer_ref["external_id"]
                            if customer_ref
                            else str(order["customer_id"]),
                            "name": order["display_name"] or "Покупатель",
                            "contact": order["contact_reference"],
                        },
                        "lines": [
                            {
                                "id": line["external_id"] or str(line["product_id"]),
                                "name": line["name"],
                                "article": line["sku"],
                                "quantity": f"{Decimal(line['quantity']):f}",
                                "unit_price": f"{Decimal(line['unit_price']):.2f}",
                                "amount": f"{Decimal(line['quantity']) * Decimal(line['unit_price']):.2f}",  # noqa: E501
                            }
                            for line in lines
                        ],
                    }
                )
                if mark_exported:
                    # Link platform-owned products/customers under the ids 1C will echo back.
                    for line in lines:
                        if line["external_id"] is None:
                            store.save_ref(
                                uuid4(),
                                "PRODUCT",
                                str(line["product_id"]),
                                line["product_id"],
                                content_hash=None,
                                entity_version=None,
                                origin="PLATFORM",
                            )
                    if customer_ref is None:
                        store.save_ref(
                            uuid4(),
                            "CUSTOMER",
                            str(order["customer_id"]),
                            order["customer_id"],
                            content_hash=None,
                            entity_version=None,
                            origin="PLATFORM",
                        )
                    store.save_ref(
                        exported["id"] if exported else uuid4(),
                        "ORDER",
                        str(order["id"]),
                        order["id"],
                        content_hash=digest,
                        entity_version=order["version"],
                        origin="PLATFORM",
                        metadata={"exported_at": datetime.now(UTC).isoformat()},
                    )
            repository.append_audit(
                uuid4(),
                uuid4(),
                principal.actor_scope,
                "ONEC_ORDERS_EXPORTED",
                "order",
                None,
                {"count": len(documents), "marked": mark_exported},
            )
        return write_orders(documents, datetime.now(UTC).replace(tzinfo=None)), len(documents)
