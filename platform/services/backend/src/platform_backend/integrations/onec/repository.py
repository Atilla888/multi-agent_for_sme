"""SQL for the 1C sync. Runs inside ``PostgresDatabase.transaction`` (runtime role, RLS bound
to one business); every statement also carries the business predicate, like the core
repository. Updates of existing rows are optimistic: ``WHERE version = expected``."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

SOURCE = "ONEC"


class OneCRepository:
    def __init__(self, connection: psycopg.Connection[Any], business_id: UUID) -> None:
        self._connection = connection
        self.business_id = business_id

    def _one(self, sql: str, params: Sequence[object]) -> dict[str, Any] | None:
        row: dict[str, Any] | None = self._connection.execute(sql, params).fetchone()
        return row

    def _all(self, sql: str, params: Sequence[object]) -> list[dict[str, Any]]:
        return list(self._connection.execute(sql, params).fetchall())

    # ------------------------------------------------------------------ business

    def business_timezone(self) -> str:
        row = self._one("SELECT timezone FROM businesses WHERE id=%s", (self.business_id,))
        return str(row["timezone"]) if row else "UTC"

    # ------------------------------------------------------------------ external refs

    def refs(self, entity_type: str, keys: Sequence[str]) -> dict[str, dict[str, Any]]:
        if not keys:
            return {}
        rows = self._all(
            "SELECT id,external_id,entity_id,origin,content_hash,entity_version,metadata "
            "FROM external_refs WHERE business_id=%s AND source=%s AND entity_type=%s "
            "AND external_id = ANY(%s) FOR UPDATE",
            (self.business_id, SOURCE, entity_type, list(keys)),
        )
        return {row["external_id"]: row for row in rows}

    def ref_for_entity(self, entity_type: str, entity_id: UUID) -> dict[str, Any] | None:
        return self._one(
            "SELECT id,external_id,entity_id,origin,content_hash,entity_version,metadata "
            "FROM external_refs WHERE business_id=%s AND source=%s AND entity_type=%s "
            "AND entity_id=%s",
            (self.business_id, SOURCE, entity_type, entity_id),
        )

    def save_ref(
        self,
        ref_id: UUID,
        entity_type: str,
        external_id: str,
        entity_id: UUID,
        *,
        content_hash: str | None,
        entity_version: int | None,
        external_version: str | None = None,
        origin: str = "EXTERNAL",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._connection.execute(
            "INSERT INTO external_refs(business_id,id,source,entity_type,external_id,entity_id,"
            "origin,content_hash,entity_version,external_version,metadata) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (business_id,source,entity_type,external_id) DO UPDATE SET "
            "entity_id=EXCLUDED.entity_id, content_hash=EXCLUDED.content_hash, "
            "entity_version=EXCLUDED.entity_version, "
            "external_version=EXCLUDED.external_version, metadata=EXCLUDED.metadata, "
            "last_synced_at=now(), updated_at=now(), version=external_refs.version+1",
            (
                self.business_id,
                ref_id,
                SOURCE,
                entity_type,
                external_id,
                entity_id,
                origin,
                content_hash,
                entity_version,
                external_version,
                Jsonb(metadata or {}),
            ),
        )

    # ------------------------------------------------------------------ products

    _PRODUCT = "SELECT id,sku,name,unit_price,currency,active,version FROM products "

    def product(self, product_id: UUID) -> dict[str, Any] | None:
        return self._one(
            self._PRODUCT + "WHERE business_id=%s AND id=%s FOR UPDATE",
            (self.business_id, product_id),
        )

    def product_by_sku(self, sku: str) -> dict[str, Any] | None:
        return self._one(
            self._PRODUCT + "WHERE business_id=%s AND sku=%s FOR UPDATE",
            (self.business_id, sku),
        )

    def insert_product(
        self,
        product_id: UUID,
        sku: str,
        name: str,
        price: Decimal,
        currency: str,
        active: bool,
    ) -> int:
        self._connection.execute(
            "INSERT INTO products(business_id,id,sku,name,unit_price,currency,active,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,now())",
            (self.business_id, product_id, sku, name, price, currency, active),
        )
        return 1

    def update_product(
        self,
        product_id: UUID,
        expected_version: int,
        sku: str,
        name: str,
        price: Decimal,
        currency: str,
        active: bool,
    ) -> int | None:
        row = self._one(
            "UPDATE products SET sku=%s,name=%s,unit_price=%s,currency=%s,active=%s,"
            "version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s RETURNING version",
            (sku, name, price, currency, active, self.business_id, product_id, expected_version),
        )
        return int(row["version"]) if row else None

    # ------------------------------------------------------------------ inventory

    def inventory(self, product_id: UUID) -> dict[str, Any] | None:
        return self._one(
            "SELECT id,available_qty,reserved_qty,version FROM inventory "
            "WHERE business_id=%s AND product_id=%s FOR UPDATE",
            (self.business_id, product_id),
        )

    def insert_inventory(self, inventory_id: UUID, product_id: UUID, available: Decimal) -> int:
        self._connection.execute(
            "INSERT INTO inventory(business_id,id,product_id,available_qty,reserved_qty,"
            "updated_at) VALUES (%s,%s,%s,%s,0,now())",
            (self.business_id, inventory_id, product_id, available),
        )
        return 1

    def update_inventory(
        self, inventory_id: UUID, expected_version: int, available: Decimal
    ) -> int | None:
        row = self._one(
            "UPDATE inventory SET available_qty=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s RETURNING version",
            (available, self.business_id, inventory_id, expected_version),
        )
        return int(row["version"]) if row else None

    # ------------------------------------------------------------------ customers

    def customer(self, customer_id: UUID) -> dict[str, Any] | None:
        return self._one(
            "SELECT id,display_name,contact_reference,version FROM customers "
            "WHERE business_id=%s AND id=%s FOR UPDATE",
            (self.business_id, customer_id),
        )

    def insert_customer(self, customer_id: UUID, name: str, contact: str | None) -> int:
        self._connection.execute(
            "INSERT INTO customers(business_id,id,display_name,contact_reference,updated_at) "
            "VALUES (%s,%s,%s,%s,now())",
            (self.business_id, customer_id, name, contact),
        )
        return 1

    def update_customer(
        self, customer_id: UUID, expected_version: int, name: str, contact: str | None
    ) -> int | None:
        row = self._one(
            "UPDATE customers SET display_name=%s,contact_reference=%s,version=version+1,"
            "updated_at=now() WHERE business_id=%s AND id=%s AND version=%s RETURNING version",
            (name, contact, self.business_id, customer_id, expected_version),
        )
        return int(row["version"]) if row else None

    # ------------------------------------------------------------------ orders

    def order(self, order_id: UUID) -> dict[str, Any] | None:
        return self._one(
            "SELECT id,customer_id,status,currency,version FROM orders "
            "WHERE business_id=%s AND id=%s FOR UPDATE",
            (self.business_id, order_id),
        )

    def insert_order(
        self,
        order_id: UUID,
        customer_id: UUID,
        status: str,
        currency: str,
        local_time: datetime,
    ) -> int:
        # 1C stores local time without a zone: interpret it in the business's timezone.
        self._connection.execute(
            "INSERT INTO orders(business_id,id,customer_id,status,currency,created_at,updated_at) "
            "SELECT %s,%s,%s,%s,%s,(%s::timestamp AT TIME ZONE b.timezone),now() "
            "FROM businesses b WHERE b.id=%s",
            (
                self.business_id,
                order_id,
                customer_id,
                status,
                currency,
                local_time,
                self.business_id,
            ),
        )
        return 1

    def update_order(
        self,
        order_id: UUID,
        expected_version: int,
        customer_id: UUID,
        status: str,
        currency: str,
        local_time: datetime,
    ) -> int | None:
        row = self._one(
            "UPDATE orders o SET customer_id=%s,status=%s,currency=%s,"
            "created_at=(%s::timestamp AT TIME ZONE b.timezone),version=o.version+1,"
            "updated_at=now() FROM businesses b "
            "WHERE b.id=o.business_id AND o.business_id=%s AND o.id=%s AND o.version=%s "
            "RETURNING o.version",
            (
                customer_id,
                status,
                currency,
                local_time,
                self.business_id,
                order_id,
                expected_version,
            ),
        )
        return int(row["version"]) if row else None

    def set_order_status(self, order_id: UUID, expected_version: int, status: str) -> int | None:
        row = self._one(
            "UPDATE orders SET status=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s RETURNING version",
            (status, self.business_id, order_id, expected_version),
        )
        return int(row["version"]) if row else None

    def order_items(self, order_id: UUID) -> list[dict[str, Any]]:
        return self._all(
            "SELECT id,product_id,quantity,reserved_qty,unit_price,version FROM order_items "
            "WHERE business_id=%s AND order_id=%s FOR UPDATE",
            (self.business_id, order_id),
        )

    def insert_order_item(
        self, item_id: UUID, order_id: UUID, product_id: UUID, quantity: Decimal, price: Decimal
    ) -> None:
        self._connection.execute(
            "INSERT INTO order_items(business_id,id,order_id,product_id,quantity,reserved_qty,"
            "unit_price,updated_at) VALUES (%s,%s,%s,%s,%s,0,%s,now())",
            (self.business_id, item_id, order_id, product_id, quantity, price),
        )

    def update_order_item(
        self, item_id: UUID, expected_version: int, quantity: Decimal, price: Decimal
    ) -> bool:
        cursor = self._connection.execute(
            "UPDATE order_items SET quantity=%s,unit_price=%s,"
            "reserved_qty=LEAST(reserved_qty,%s),version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s",
            (quantity, price, quantity, self.business_id, item_id, expected_version),
        )
        return cursor.rowcount == 1

    def delete_order_item(self, item_id: UUID, expected_version: int) -> bool:
        cursor = self._connection.execute(
            "DELETE FROM order_items WHERE business_id=%s AND id=%s AND version=%s",
            (self.business_id, item_id, expected_version),
        )
        return cursor.rowcount == 1

    # ------------------------------------------------------------------ export

    def confirmed_platform_orders(self, limit: int) -> list[dict[str, Any]]:
        """Confirmed orders that did not come from 1C, with local time and customer."""
        return self._all(
            "SELECT o.id,o.currency,o.version,o.customer_id,"
            "(o.created_at AT TIME ZONE b.timezone) AS created_local,"
            "c.display_name,c.contact_reference "
            "FROM orders o JOIN businesses b ON b.id=o.business_id "
            "JOIN customers c ON c.business_id=o.business_id AND c.id=o.customer_id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED' AND NOT EXISTS ("
            " SELECT 1 FROM external_refs r WHERE r.business_id=o.business_id "
            " AND r.source='ONEC' AND r.entity_type='ORDER' AND r.entity_id=o.id "
            " AND r.origin='EXTERNAL') "
            "ORDER BY o.created_at,o.id LIMIT %s",
            (self.business_id, limit),
        )

    def export_lines(self, order_id: UUID) -> list[dict[str, Any]]:
        return self._all(
            "SELECT i.product_id,i.quantity,i.unit_price,p.sku,p.name,r.external_id "
            "FROM order_items i JOIN products p ON p.business_id=i.business_id "
            "AND p.id=i.product_id LEFT JOIN external_refs r ON r.business_id=i.business_id "
            "AND r.source='ONEC' AND r.entity_type='PRODUCT' AND r.entity_id=i.product_id "
            "WHERE i.business_id=%s AND i.order_id=%s ORDER BY p.sku,i.id",
            (self.business_id, order_id),
        )

    # ------------------------------------------------------------------ sync runs

    _RUN = (
        "SELECT id,source,transport,status,requested_by,counts,warnings,error_code,"
        "error_message,started_at,finished_at FROM integration_sync_runs "
    )

    def expire_stale_runs(self, older_than_minutes: int) -> None:
        self._connection.execute(
            "UPDATE integration_sync_runs SET status='FAILED',error_code='ABANDONED',"
            "error_message='The run stopped without finishing',finished_at=now(),"
            "updated_at=now(),version=version+1 WHERE business_id=%s AND status='RUNNING' "
            "AND started_at < now() - make_interval(mins => %s)",
            (self.business_id, older_than_minutes),
        )

    def running_run(self) -> dict[str, Any] | None:
        return self._one(
            self._RUN + "WHERE business_id=%s AND source=%s AND status='RUNNING'",
            (self.business_id, SOURCE),
        )

    def insert_run(self, run_id: UUID, transport: str, requested_by: str) -> None:
        self._connection.execute(
            "INSERT INTO integration_sync_runs(business_id,id,source,transport,status,"
            "requested_by) VALUES (%s,%s,%s,%s,'RUNNING',%s)",
            (self.business_id, run_id, SOURCE, transport, requested_by),
        )

    def finish_run(
        self,
        run_id: UUID,
        status: str,
        counts: dict[str, Any],
        warnings: list[str],
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE integration_sync_runs SET status=%s,counts=%s,warnings=%s,error_code=%s,"
            "error_message=%s,finished_at=now(),updated_at=now(),version=version+1 "
            "WHERE business_id=%s AND id=%s",
            (
                status,
                Jsonb(counts),
                Jsonb(warnings),
                error_code,
                error_message,
                self.business_id,
                run_id,
            ),
        )

    def run(self, run_id: UUID) -> dict[str, Any] | None:
        return self._one(self._RUN + "WHERE business_id=%s AND id=%s", (self.business_id, run_id))

    def runs(self, limit: int) -> list[dict[str, Any]]:
        return self._all(
            self._RUN + "WHERE business_id=%s ORDER BY started_at DESC,id LIMIT %s",
            (self.business_id, limit),
        )

    # ------------------------------------------------------------------ connection

    def connection_settings(self) -> dict[str, Any] | None:
        return self._one(
            "SELECT id,transport,base_url,username,secret_reference,settings,enabled,version,"
            "updated_at FROM erp_connections WHERE business_id=%s AND source=%s",
            (self.business_id, SOURCE),
        )

    def save_connection_settings(
        self,
        expected_version: int | None,
        connection_id: UUID,
        transport: str,
        base_url: str | None,
        username: str | None,
        secret_reference: str | None,
        settings: dict[str, Any],
        enabled: bool,
    ) -> int | None:
        if expected_version is None:
            row = self._one(
                "INSERT INTO erp_connections(business_id,id,source,transport,base_url,username,"
                "secret_reference,settings,enabled) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (business_id,source) DO NOTHING RETURNING version",
                (
                    self.business_id,
                    connection_id,
                    SOURCE,
                    transport,
                    base_url,
                    username,
                    secret_reference,
                    Jsonb(settings),
                    enabled,
                ),
            )
        else:
            row = self._one(
                "UPDATE erp_connections SET transport=%s,base_url=%s,username=%s,"
                "secret_reference=%s,settings=%s,enabled=%s,version=version+1,updated_at=now() "
                "WHERE business_id=%s AND source=%s AND version=%s RETURNING version",
                (
                    transport,
                    base_url,
                    username,
                    secret_reference,
                    Jsonb(settings),
                    enabled,
                    self.business_id,
                    SOURCE,
                    expected_version,
                ),
            )
        return int(row["version"]) if row else None
