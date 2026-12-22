"""Tenant-scoped PostgreSQL adapters; every query also carries a tenant predicate."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid5

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from platform_backend.domain.catalog import product_model
from platform_backend.domain.models import (
    Customer,
    Inventory,
    Money,
    Order,
    OrderItem,
    OrderStatus,
    Product,
)

if TYPE_CHECKING:
    from platform_backend.application.store_import import StoreImporter
    from platform_backend.integrations.onec.repository import OneCRepository
    from platform_backend.knowledge.repository import KnowledgeRepository
    from platform_backend.repositories.shop_facts import ShopFacts


# Catalog names spell colours in English ("New Balance 530 White EU 42"), while customers
# write "белые" or "ақ". A Russian or Kazakh colour word is searched as its English one.
_COLOUR_STEMS: tuple[tuple[str, str], ...] = (
    ("бел", "white"),
    ("ақ", "white"),
    ("чёрн", "black"),
    ("черн", "black"),
    ("қара", "black"),
    ("сер", "grey"),
    ("сұр", "grey"),
    ("зел", "green"),
    ("жасыл", "green"),
    ("красн", "red"),
    ("қызыл", "red"),
    ("коричн", "brown"),
    ("қоңыр", "brown"),
    ("беж", "beige"),
    ("кремов", "cream"),
    ("темно-син", "navy"),
    ("тёмно-син", "navy"),
)


def _catalog_word(word: str) -> str:
    for stem, colour in _COLOUR_STEMS:
        # Short Kazakh stems ("ақ") must be the whole word; Russian ones are prefixes.
        if word == stem or (len(stem) > 2 and word.startswith(stem)):
            return colour
    return word


def search_words(query: str | None) -> list[str]:
    """Lower-case search words; each one must match on its own (at most 8, no blanks)."""
    if not query:
        return []
    return [_catalog_word(word) for word in query.lower().split() if word][:8]


# "Running low" in the catalog: this many units or fewer left, but not zero.
LOW_STOCK_MAX = 2

# Limits a list to the customers an operator is assigned to (the same rule as
# operator_assigned_to_customer); a NULL operator means no limit. Filtering here and not only
# after the page is read keeps other people's rows from filling an operator's page.
_ASSIGNED = (
    "(%s::uuid IS NULL OR {customer} IN (SELECT ac.customer_id FROM escalations ae "
    "JOIN agent_runs ar ON ar.business_id=ae.business_id AND ar.id=ae.run_id "
    "JOIN messages am ON am.business_id=ar.business_id AND am.id=ar.message_id "
    "JOIN conversations ac ON ac.business_id=am.business_id AND ac.id=am.conversation_id "
    "WHERE ae.business_id=%s AND ae.assigned_user_id=%s AND ae.status IN ('OPEN','CLAIMED') "
    "AND ac.customer_id IS NOT NULL))"
)


class PostgresDatabase:
    def __init__(self, runtime_url: str) -> None:
        self._runtime_url = runtime_url

    @contextmanager
    def transaction(self, business_id: UUID) -> Iterator[PostgresRepository]:
        with psycopg.connect(
            self._runtime_url, autocommit=True, row_factory=dict_row
        ) as connection:
            with connection.transaction():
                connection.execute(
                    "SELECT set_config('app.current_business_id', %s, true)",
                    (str(business_id),),
                )
                yield PostgresRepository(connection, business_id)


class PostgresRepository:
    """One short transaction, bound to one trusted business ID."""

    def __init__(self, connection: psycopg.Connection[Any], business_id: UUID) -> None:
        self._connection = connection
        self.business_id = business_id

    @property
    def knowledge(self) -> KnowledgeRepository:
        """M07 adapter shares this authorized, tenant-bound transaction."""
        from platform_backend.knowledge.repository import KnowledgeRepository

        return KnowledgeRepository(self._connection, self.business_id)

    @property
    def onec(self) -> OneCRepository:
        """1C integration adapter sharing this authorized, tenant-bound transaction."""
        from platform_backend.integrations.onec.repository import OneCRepository

        return OneCRepository(self._connection, self.business_id)

    @property
    def facts(self) -> ShopFacts:
        """Shop-wide figures for the owner's assistant, in this tenant-bound transaction."""
        from platform_backend.repositories.shop_facts import ShopFacts

        return ShopFacts(self._connection, self.business_id)

    @property
    def store_importer(self) -> StoreImporter:
        """Owner CSV uploads share this authorized, tenant-bound transaction."""
        from platform_backend.application.store_import import StoreImporter

        return StoreImporter(self._connection, self.business_id)

    def get_product(self, product_id: UUID, *, lock: bool = False) -> Product | None:
        suffix = " FOR UPDATE" if lock else ""
        row = self._connection.execute(
            "SELECT business_id,id,sku,name,unit_price,currency,active,version "
            "FROM products WHERE business_id=%s AND id=%s" + suffix,
            (self.business_id, product_id),
        ).fetchone()
        return self._product(row) if row else None

    def search_products(
        self,
        query: str,
        limit: int,
        after: tuple[str, UUID] | None = None,
        *,
        active: bool = True,
    ) -> list[Product]:
        after_name = after[0] if after else None
        after_id = after[1] if after else None
        # Every word must appear in the name, in any order: "Air Force 1 42" finds
        # "Nike Air Force 1 '07, белый, размер 42". A whole SKU still matches too.
        rows = self._connection.execute(
            "SELECT business_id,id,sku,name,unit_price,currency,active,version "
            "FROM products WHERE business_id=%s AND active=%s "
            "AND (strpos(lower(sku),lower(%s))>0 "
            "  OR NOT EXISTS (SELECT 1 FROM unnest(%s::text[]) AS w(word) "
            "    WHERE strpos(lower(name),w.word)=0)) "
            "AND (%s::text IS NULL OR name>%s OR (name=%s AND id>%s::uuid)) "
            "ORDER BY name,id LIMIT %s",
            (
                self.business_id,
                active,
                query,
                search_words(query),
                after_name,
                after_name,
                after_name,
                after_id,
                limit,
            ),
        ).fetchall()
        return [self._product(row) for row in rows]

    def get_inventory(self, product_id: UUID, *, lock: bool = False) -> Inventory | None:
        suffix = " FOR UPDATE" if lock else ""
        row = self._connection.execute(
            "SELECT business_id,id,product_id,available_qty,reserved_qty,version,"
            "updated_at AS observed_at "
            "FROM inventory WHERE business_id=%s AND product_id=%s" + suffix,
            (self.business_id, product_id),
        ).fetchone()
        return self._inventory(row) if row else None

    def get_customer(self, customer_id: UUID) -> Customer | None:
        row = self._connection.execute(
            "SELECT business_id,id,display_name,version FROM customers "
            "WHERE business_id=%s AND id=%s",
            (self.business_id, customer_id),
        ).fetchone()
        return Customer(**row) if row else None

    def product_names(self, product_ids: Sequence[UUID]) -> dict[UUID, str]:
        """Names of the given products, for labelling order lines."""
        if not product_ids:
            return {}
        rows = self._connection.execute(
            "SELECT id,name FROM products WHERE business_id=%s AND id = ANY(%s::uuid[])",
            (self.business_id, list(product_ids)),
        ).fetchall()
        return {row["id"]: row["name"] for row in rows}

    def get_order(self, order_id: UUID, *, lock: bool = False) -> Order | None:
        suffix = " FOR UPDATE" if lock else ""
        row = self._connection.execute(
            "SELECT business_id,id,customer_id,status,currency,version,created_at,"
            "delivery_reference "
            "FROM orders WHERE business_id=%s AND id=%s" + suffix,
            (self.business_id, order_id),
        ).fetchone()
        if row is None:
            return None
        lines = self._connection.execute(
            "SELECT id,product_id,quantity,reserved_qty,unit_price,version "
            "FROM order_items WHERE business_id=%s AND order_id=%s ORDER BY product_id,id",
            (self.business_id, order_id),
        ).fetchall()
        items = tuple(
            OrderItem(
                id=line["id"],
                product_id=line["product_id"],
                quantity=line["quantity"],
                reserved_qty=line["reserved_qty"],
                price=Money(line["unit_price"], row["currency"]),
                version=line["version"],
            )
            for line in lines
        )
        return Order(
            business_id=row["business_id"],
            id=row["id"],
            customer_id=row["customer_id"],
            status=OrderStatus(row["status"]),
            currency=row["currency"],
            version=row["version"],
            items=items,
            created_at=row["created_at"],
            delivery_reference=row["delivery_reference"],
        )

    def operator_assigned_to_customer(self, user_id: UUID, customer_id: UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM escalations e "
            "JOIN agent_runs r ON r.business_id=e.business_id AND r.id=e.run_id "
            "JOIN messages m ON m.business_id=r.business_id AND m.id=r.message_id "
            "JOIN conversations c ON c.business_id=m.business_id AND c.id=m.conversation_id "
            "WHERE e.business_id=%s AND e.assigned_user_id=%s AND c.customer_id=%s "
            "AND e.status IN ('OPEN','CLAIMED') LIMIT 1",
            (self.business_id, user_id, customer_id),
        ).fetchone()
        return row is not None

    def attention_counts(self, operator_id: UUID | None) -> dict[str, int]:
        """Escalated conversations and orders waiting for a person. With an operator, only
        those of the customers assigned to them (the rule in security/policy.py)."""
        row = self._connection.execute(
            "SELECT (SELECT count(*) FROM conversations c WHERE c.business_id=%s "  # noqa: S608 - only a constant
            "AND c.status='ESCALATED' AND c.customer_id IS NOT NULL "
            f"AND {_ASSIGNED.format(customer='c.customer_id')}) AS conversations,"
            "(SELECT count(*) FROM orders o WHERE o.business_id=%s "
            "AND o.status='NEEDS_ATTENTION' "
            f"AND {_ASSIGNED.format(customer='o.customer_id')}) AS orders",
            (
                self.business_id,
                *self._assigned(operator_id),
                self.business_id,
                *self._assigned(operator_id),
            ),
        ).fetchone()
        return {"conversations": row["conversations"], "orders": row["orders"]} if row else {}

    def _assigned(self, operator_id: UUID | None) -> tuple[Any, ...]:
        """Parameters of _ASSIGNED."""
        return (operator_id, self.business_id, operator_id)

    def get_membership_role(self, user_id: UUID) -> str | None:
        row = self._connection.execute(
            "SELECT role FROM business_memberships WHERE business_id=%s AND user_id=%s",
            (self.business_id, user_id),
        ).fetchone()
        return str(row["role"]) if row else None

    def lookup_app_user_id(self, issuer: str, subject: str) -> UUID | None:
        row = self._connection.execute(
            "SELECT public.lookup_app_user_id(%s,%s) AS id", (issuer, subject)
        ).fetchone()
        return row["id"] if row else None

    def get_staff_display_name(self, user_id: UUID) -> str | None:
        """The profile name a member of this business chose; None when it is not set."""
        row = self._connection.execute(
            "SELECT public.get_staff_display_name(%s) AS name", (user_id,)
        ).fetchone()
        return row["name"] if row else None

    def set_staff_display_name(
        self, user_id: UUID, name: str, actor_scope: str, correlation_id: UUID
    ) -> str | None:
        """Save a member's profile name; audited. None when they are not a member here."""
        row = self._connection.execute(
            "SELECT public.set_staff_display_name(%s,%s) AS name", (user_id, name)
        ).fetchone()
        if row is None or row["name"] is None:
            return None
        self._connection.execute(
            "INSERT INTO audit_logs(business_id,id,correlation_id,actor_scope,event_type,"
            "resource_type,resource_id,detail) "
            "VALUES (%s,gen_random_uuid(),%s,%s,'STAFF_PROFILE_RENAMED','APP_USER',%s,%s)",
            (self.business_id, correlation_id, actor_scope, user_id, Jsonb({})),
        )
        return str(row["name"])

    def get_customer_identity(self, channel: str, external_user_id: str) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,customer_id,channel,external_user_id,version "
            "FROM customer_identities WHERE business_id=%s AND channel=%s "
            "AND external_user_id=%s",
            (self.business_id, channel, external_user_id),
        ).fetchone()

    def identity_links_customer(self, identity_id: UUID, customer_id: UUID) -> bool:
        return (
            self._connection.execute(
                "SELECT 1 FROM customer_identities WHERE business_id=%s AND id=%s "
                "AND customer_id=%s",
                (self.business_id, identity_id, customer_id),
            ).fetchone()
            is not None
        )

    def insert_customer_identity(
        self, customer_id: UUID, identity_id: UUID, channel: str, external_user_id: str
    ) -> None:
        self._connection.execute(
            "INSERT INTO customers(business_id,id,updated_at) VALUES (%s,%s,now())",
            (self.business_id, customer_id),
        )
        self._connection.execute(
            "INSERT INTO customer_identities"
            "(business_id,id,customer_id,channel,external_user_id,link_method,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,'FIRST_CONTACT',now())",
            (self.business_id, identity_id, customer_id, channel, external_user_id),
        )

    def insert_order(self, order_id: UUID, customer_id: UUID, currency: str) -> None:
        self._connection.execute(
            "INSERT INTO orders(business_id,id,customer_id,status,currency,updated_at) "
            "VALUES (%s,%s,%s,'CREATED',%s,now())",
            (self.business_id, order_id, customer_id, currency),
        )

    def insert_order_item(
        self, item_id: UUID, order_id: UUID, product_id: UUID, quantity: Decimal, price: Decimal
    ) -> None:
        self._connection.execute(
            "INSERT INTO order_items"
            "(business_id,id,order_id,product_id,quantity,reserved_qty,unit_price,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,0,%s,now())",
            (self.business_id, item_id, order_id, product_id, quantity, price),
        )

    def decrement_inventory(self, product_id: UUID, quantity: Decimal, version: int) -> int | None:
        row = self._connection.execute(
            "UPDATE inventory SET available_qty=available_qty-%s, reserved_qty=reserved_qty+%s, "
            "version=version+1, updated_at=now() WHERE business_id=%s AND product_id=%s "
            "AND version=%s AND available_qty >= %s RETURNING version",
            (quantity, quantity, self.business_id, product_id, version, quantity),
        ).fetchone()
        return int(row["version"]) if row else None

    def mark_order_item_reserved(self, item_id: UUID, quantity: Decimal) -> bool:
        cursor = self._connection.execute(
            "UPDATE order_items SET reserved_qty=reserved_qty+%s, version=version+1, "
            "updated_at=now() WHERE business_id=%s AND id=%s AND reserved_qty=0",
            (quantity, self.business_id, item_id),
        )
        return cursor.rowcount == 1

    def release_inventory(self, product_id: UUID, quantity: Decimal) -> bool:
        """Put reserved stock back on sale; False when less than that is reserved."""
        cursor = self._connection.execute(
            "UPDATE inventory SET available_qty=available_qty+%s, reserved_qty=reserved_qty-%s, "
            "version=version+1, updated_at=now() WHERE business_id=%s AND product_id=%s "
            "AND reserved_qty >= %s",
            (quantity, quantity, self.business_id, product_id, quantity),
        )
        return cursor.rowcount == 1

    def set_order_item_reserved(
        self, item_id: UUID, expected_version: int, reserved: Decimal
    ) -> bool:
        cursor = self._connection.execute(
            "UPDATE order_items SET reserved_qty=%s, version=version+1, updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s",
            (reserved, self.business_id, item_id, expected_version),
        )
        return cursor.rowcount == 1

    def set_order_status(
        self, order_id: UUID, expected_version: int, status: OrderStatus
    ) -> int | None:
        row = self._connection.execute(
            "UPDATE orders SET status=%s, version=version+1, updated_at=now() "
            "WHERE business_id=%s AND id=%s AND version=%s RETURNING version",
            (status.value, self.business_id, order_id, expected_version),
        ).fetchone()
        return int(row["version"]) if row else None

    def append_audit(
        self,
        audit_id: UUID,
        correlation_id: UUID,
        actor_scope: str,
        event_type: str,
        resource_type: str,
        resource_id: UUID | None,
        detail: dict[str, Any],
        run_id: UUID | None = None,
    ) -> None:
        self._connection.execute(
            "INSERT INTO audit_logs"
            "(business_id,id,run_id,correlation_id,actor_scope,event_type,"
            "resource_type,resource_id,detail) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                self.business_id,
                audit_id,
                run_id,
                correlation_id,
                actor_scope,
                event_type,
                resource_type,
                resource_id,
                Jsonb(detail),
            ),
        )

    def get_operation(self, tool_name: str, actor_scope: str, key: str) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,canonical_payload_hash,status,result,error_code,run_id "
            "FROM idempotency_operations WHERE business_id=%s AND tool_name=%s "
            "AND actor_scope=%s AND operation_key=%s FOR UPDATE",
            (self.business_id, tool_name, actor_scope, key),
        ).fetchone()

    def admit_operation(
        self,
        operation_id: UUID,
        key: str,
        tool_name: str,
        digest: str,
        actor_scope: str,
        run_id: UUID,
    ) -> bool:
        row = self._connection.execute(
            "INSERT INTO idempotency_operations"
            "(business_id,id,operation_key,tool_name,canonical_payload_hash,"
            "actor_scope,status,run_id,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,'STARTED',%s,now()) "
            "ON CONFLICT (business_id,tool_name,actor_scope,operation_key) DO NOTHING RETURNING id",
            (self.business_id, operation_id, key, tool_name, digest, actor_scope, run_id),
        ).fetchone()
        return row is not None

    def finish_operation(
        self,
        operation_id: UUID,
        status: str,
        result: dict[str, Any] | None,
        error_code: str | None,
    ) -> None:
        self._connection.execute(
            "UPDATE idempotency_operations SET status=%s,result=%s,error_code=%s,"
            "version=version+1,updated_at=now() WHERE business_id=%s AND id=%s "
            "AND status='STARTED'",
            (
                status,
                Jsonb(result) if result is not None else None,
                error_code,
                self.business_id,
                operation_id,
            ),
        )

    def mark_operation_unknown(self, operation_id: UUID) -> bool:
        row = self._connection.execute(
            "UPDATE idempotency_operations SET status='UNKNOWN',"
            "error_code='OUTCOME_UNKNOWN',reconcile_after=now()+interval '1 minute',"
            "version=version+1,updated_at=now() WHERE business_id=%s AND id=%s "
            "AND status='STARTED' RETURNING id",
            (self.business_id, operation_id),
        ).fetchone()
        return row is not None

    def insert_tool_call(self, call_id: UUID, run_id: UUID, tool_name: str) -> None:
        self._connection.execute(
            "INSERT INTO tool_calls"
            "(business_id,id,run_id,tool_name,attempt,status,updated_at) "
            "VALUES (%s,%s,%s,%s,1,'STARTED',now())",
            (self.business_id, call_id, run_id, tool_name),
        )

    def finish_tool_call(
        self,
        call_id: UUID,
        status: str,
        error_code: str | None,
        summary: dict[str, Any],
        operation_id: UUID | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE tool_calls SET status=%s,error_code=%s,result_summary=%s,operation_id=%s,"
            "version=version+1,updated_at=now() WHERE business_id=%s AND id=%s",
            (
                status,
                error_code,
                Jsonb(summary),
                operation_id,
                self.business_id,
                call_id,
            ),
        )

    def insert_escalation(self, escalation_id: UUID, run_id: UUID, reason: str) -> None:
        self._connection.execute(
            "INSERT INTO escalations"
            "(business_id,id,run_id,reason_code,status,expected_resume_revision,updated_at) "
            "VALUES (%s,%s,%s,%s,'OPEN',0,now())",
            (self.business_id, escalation_id, run_id, reason),
        )

    def get_run_status(self, run_id: UUID) -> tuple[str, datetime, str | None] | None:
        row = self._connection.execute(
            "SELECT status,deadline,active_agent FROM agent_runs WHERE business_id=%s AND id=%s",
            (self.business_id, run_id),
        ).fetchone()
        return (row["status"], row["deadline"], row["active_agent"]) if row else None

    def get_run_context(self, run_id: UUID) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT r.id,r.status,r.active_agent,r.mode,r.resume_revision,r.version,"
            "m.conversation_id FROM agent_runs r JOIN messages m "
            "ON m.business_id=r.business_id AND m.id=r.message_id "
            "WHERE r.business_id=%s AND r.id=%s",
            (self.business_id, run_id),
        ).fetchone()

    def list_run_operations(self, run_id: UUID, limit: int) -> list[dict[str, Any]]:
        return self._connection.execute(
            "SELECT id,tool_name,status,error_code,version,updated_at "
            "FROM idempotency_operations WHERE business_id=%s AND run_id=%s "
            "ORDER BY updated_at DESC,id DESC LIMIT %s",
            (self.business_id, run_id, limit),
        ).fetchall()

    def list_unresolved_run_operations(self, run_id: UUID) -> list[dict[str, Any]]:
        return self._connection.execute(
            "SELECT id,tool_name,status,error_code,version,updated_at "
            "FROM idempotency_operations WHERE business_id=%s AND run_id=%s "
            "AND status IN ('STARTED','UNKNOWN') ORDER BY updated_at DESC,id DESC",
            (self.business_id, run_id),
        ).fetchall()

    def get_conversation(self, conversation_id: UUID) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,customer_id,identity_id,owner_user_id,status,version,updated_at "
            "FROM conversations WHERE business_id=%s AND id=%s",
            (self.business_id, conversation_id),
        ).fetchone()

    def list_conversation_messages(self, conversation_id: UUID, limit: int) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            "SELECT m.id,m.direction,m.body,m.status,m.version,m.created_at,"
            "EXISTS (SELECT 1 FROM audit_logs e WHERE e.business_id=m.business_id "
            "AND e.resource_type='message' AND e.resource_id=m.id "
            "AND e.event_type='STAFF_MESSAGE_EDITED') AS edited "
            "FROM messages m WHERE m.business_id=%s AND m.conversation_id=%s "
            "AND m.created_at > COALESCE(("
            "  SELECT MAX(a.created_at) FROM audit_logs a "
            "  WHERE a.business_id=m.business_id AND a.resource_type='conversation' "
            "  AND a.resource_id=m.conversation_id AND a.event_type='STAFF_CONVERSATION_CLEARED'"
            "), '-infinity'::timestamptz) "
            "ORDER BY m.created_at DESC,m.id DESC LIMIT %s",
            (self.business_id, conversation_id, limit),
        ).fetchall()
        return list(reversed(rows))

    def get_conversation_message(
        self, conversation_id: UUID, message_id: UUID
    ) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,direction,body,status,provider_message_id,version,created_at "
            "FROM messages WHERE business_id=%s AND conversation_id=%s AND id=%s",
            (self.business_id, conversation_id, message_id),
        ).fetchone()

    def update_message_body(
        self, conversation_id: UUID, message_id: UUID, body: str
    ) -> dict[str, Any] | None:
        return self._connection.execute(
            "UPDATE messages SET body=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND conversation_id=%s AND id=%s AND direction='OUTBOUND' "
            "RETURNING id,direction,body,status,provider_message_id,version,created_at",
            (body, self.business_id, conversation_id, message_id),
        ).fetchone()

    # --- Channel accounts the owner connects from the app ----------------------------

    def channel_integrations(self) -> list[dict[str, Any]]:
        """Every integration of this business, newest first, with its last customer message."""
        return self._connection.execute(
            "SELECT i.id,i.channel,i.provider_account_id,i.secret_reference,i.mode,i.enabled,"
            "i.created_at,i.updated_at,"
            "(SELECT max(m.created_at) FROM messages m WHERE m.business_id=i.business_id "
            " AND m.integration_id=i.id AND m.direction='INBOUND') AS last_message_at "
            "FROM integrations i WHERE i.business_id=%s AND i.channel<>'OWNER_DASHBOARD' "
            "ORDER BY i.updated_at DESC",
            (self.business_id,),
        ).fetchall()

    def enabled_integration(self, channel: str) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,channel,provider_account_id,secret_reference,mode,enabled,updated_at "
            "FROM integrations WHERE business_id=%s AND channel=%s AND enabled "
            "ORDER BY updated_at DESC LIMIT 1",
            (self.business_id, channel),
        ).fetchone()

    def save_integration(
        self, integration_id: UUID, channel: str, provider_account_id: str, secret_reference: str
    ) -> UUID:
        """One live account per channel: the saved one is enabled, any other is switched off.

        An account this shop connected before (also by the older env setup, under another
        id) keeps its row, so its message history stays attached; returns the row's id."""
        existing = self._connection.execute(
            "SELECT id FROM integrations WHERE business_id=%s AND channel=%s "
            "AND provider_account_id=%s",
            (self.business_id, channel, provider_account_id),
        ).fetchone()
        if existing is not None:
            integration_id = existing["id"]
        self._connection.execute(
            "UPDATE integrations SET enabled=false,updated_at=now(),version=version+1 "
            "WHERE business_id=%s AND channel=%s AND id<>%s AND enabled",
            (self.business_id, channel, integration_id),
        )
        self._connection.execute(
            "INSERT INTO integrations(business_id,id,channel,provider_account_id,"
            "secret_reference,mode,enabled,updated_at) VALUES (%s,%s,%s,%s,%s,'LIVE',true,now()) "
            "ON CONFLICT (business_id,id) DO UPDATE SET provider_account_id=EXCLUDED."
            "provider_account_id,secret_reference=EXCLUDED.secret_reference,enabled=true,"
            "updated_at=now(),version=integrations.version+1",
            (self.business_id, integration_id, channel, provider_account_id, secret_reference),
        )
        return integration_id

    def disable_integrations(self, channel: str) -> list[dict[str, Any]]:
        """Switch the channel off. Rows without messages are removed so the account is free
        to connect elsewhere; rows with history stay (messages refer to them) but disabled."""
        rows = self._connection.execute(
            "SELECT id,provider_account_id,secret_reference FROM integrations "
            "WHERE business_id=%s AND channel=%s AND enabled",
            (self.business_id, channel),
        ).fetchall()
        for row in rows:
            used = self._connection.execute(
                "SELECT 1 FROM messages WHERE business_id=%s AND integration_id=%s LIMIT 1",
                (self.business_id, row["id"]),
            ).fetchone()
            if used:
                self._connection.execute(
                    "UPDATE integrations SET enabled=false,updated_at=now(),version=version+1 "
                    "WHERE business_id=%s AND id=%s",
                    (self.business_id, row["id"]),
                )
            else:
                self._connection.execute(
                    "DELETE FROM integrations WHERE business_id=%s AND id=%s",
                    (self.business_id, row["id"]),
                )
        return rows

    # --- Channel conversations (M08 WhatsApp adapter) -------------------------------

    def get_integration(self, channel: str, provider_account_id: str) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,channel,mode,enabled FROM integrations "
            "WHERE business_id=%s AND channel=%s AND provider_account_id=%s",
            (self.business_id, channel, provider_account_id),
        ).fetchone()

    def lock_sender(self, channel: str, external_user_id: str) -> None:
        """Messages from one customer take turns until this transaction ends, so copies that
        arrive together share one conversation and only the first is answered."""
        self._connection.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"{self.business_id}:{channel}:{external_user_id}",),
        )

    def chat_active_since(self, conversation_id: UUID, seconds: int) -> bool:
        """True when this conversation had any message in the last `seconds`."""
        row = self._connection.execute(
            "SELECT 1 FROM messages WHERE business_id=%s AND conversation_id=%s "
            "AND created_at > now() - make_interval(secs => %s) LIMIT 1",
            (self.business_id, conversation_id, seconds),
        ).fetchone()
        return row is not None

    def repeated_inbound(self, conversation_id: UUID, body: str, seconds: int = 20) -> bool:
        """True when the customer sent this same text moments ago (a client re-send)."""
        row = self._connection.execute(
            "SELECT 1 FROM messages WHERE business_id=%s AND conversation_id=%s "
            "AND direction='INBOUND' AND body=%s "
            "AND created_at > now() - make_interval(secs => %s) LIMIT 1",
            (self.business_id, conversation_id, body, seconds),
        ).fetchone()
        return row is not None

    def find_message_by_provider_id(
        self, integration_id: UUID, provider_message_id: str
    ) -> UUID | None:
        row = self._connection.execute(
            "SELECT id FROM messages WHERE business_id=%s AND integration_id=%s "
            "AND provider_message_id=%s",
            (self.business_id, integration_id, provider_message_id),
        ).fetchone()
        return row["id"] if row else None

    def insert_customer_with_identity(
        self,
        customer_id: UUID,
        identity_id: UUID,
        channel: str,
        external_user_id: str,
        display_name: str | None,
    ) -> None:
        self._connection.execute(
            "INSERT INTO customers(business_id,id,display_name,updated_at) VALUES (%s,%s,%s,now())",
            (self.business_id, customer_id, display_name),
        )
        self._connection.execute(
            "INSERT INTO customer_identities"
            "(business_id,id,customer_id,channel,external_user_id,link_method,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,'FIRST_CONTACT',now())",
            (self.business_id, identity_id, customer_id, channel, external_user_id),
        )

    def find_open_conversation(self, identity_id: UUID) -> UUID | None:
        row = self._connection.execute(
            "SELECT id FROM conversations WHERE business_id=%s AND identity_id=%s "
            "AND status IN ('OPEN','ESCALATED') ORDER BY created_at DESC LIMIT 1",
            (self.business_id, identity_id),
        ).fetchone()
        return row["id"] if row else None

    def find_open_customer_conversation(self, customer_id: UUID) -> UUID | None:
        """The customer's latest open conversation in any messenger."""
        row = self._connection.execute(
            "SELECT id FROM conversations WHERE business_id=%s AND customer_id=%s "
            "AND status IN ('OPEN','ESCALATED') ORDER BY updated_at DESC,id DESC LIMIT 1",
            (self.business_id, customer_id),
        ).fetchone()
        return row["id"] if row else None

    def insert_conversation(
        self, conversation_id: UUID, customer_id: UUID, identity_id: UUID
    ) -> None:
        self._connection.execute(
            "INSERT INTO conversations(business_id,id,customer_id,identity_id,status,updated_at) "
            "VALUES (%s,%s,%s,%s,'OPEN',now())",
            (self.business_id, conversation_id, customer_id, identity_id),
        )

    def find_open_owner_conversation(self, owner_user_id: UUID) -> UUID | None:
        row = self._connection.execute(
            "SELECT id FROM conversations WHERE business_id=%s AND owner_user_id=%s "
            "AND status IN ('OPEN','ESCALATED') ORDER BY created_at DESC LIMIT 1",
            (self.business_id, owner_user_id),
        ).fetchone()
        return row["id"] if row else None

    def insert_owner_conversation(self, conversation_id: UUID, owner_user_id: UUID) -> None:
        self._connection.execute(
            "INSERT INTO conversations(business_id,id,owner_user_id,status,updated_at) "
            "VALUES (%s,%s,%s,'OPEN',now())",
            (self.business_id, conversation_id, owner_user_id),
        )

    def set_conversation_status(self, conversation_id: UUID, status: str) -> None:
        self._connection.execute(
            "UPDATE conversations SET status=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s",
            (status, self.business_id, conversation_id),
        )

    def has_staff_reply(self, conversation_id: UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM audit_logs a "
            "WHERE a.business_id=%s AND a.resource_type='conversation' "
            "AND a.resource_id=%s AND a.event_type='STAFF_MESSAGE_SENT' "
            "AND a.created_at > COALESCE(("
            "  SELECT MAX(cl.created_at) FROM audit_logs cl "
            "  WHERE cl.business_id=a.business_id AND cl.resource_type='conversation' "
            "  AND cl.resource_id=a.resource_id AND cl.event_type='STAFF_CONVERSATION_CLEARED'"
            "), '-infinity'::timestamptz) LIMIT 1",
            (self.business_id, conversation_id),
        ).fetchone()
        return row is not None

    def insert_message(
        self,
        message_id: UUID,
        conversation_id: UUID,
        integration_id: UUID | None,
        provider_message_id: str | None,
        direction: str,
        body: str,
        status: str,
        correlation_id: UUID,
    ) -> None:
        self._connection.execute(
            "INSERT INTO messages(business_id,id,conversation_id,integration_id,"
            "provider_message_id,direction,body,status,correlation_id,updated_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now())",
            (
                self.business_id,
                message_id,
                conversation_id,
                integration_id,
                provider_message_id,
                direction,
                body,
                status,
                correlation_id,
            ),
        )

    def update_message_status(
        self, message_id: UUID, status: str, provider_message_id: str | None = None
    ) -> None:
        self._connection.execute(
            "UPDATE messages SET status=%s,provider_message_id=COALESCE(%s,provider_message_id),"
            "version=version+1,updated_at=now() WHERE business_id=%s AND id=%s",
            (status, provider_message_id, self.business_id, message_id),
        )

    def update_message_status_by_provider_id(self, provider_message_id: str, status: str) -> bool:
        row = self._connection.execute(
            "UPDATE messages SET status=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND provider_message_id=%s AND direction='OUTBOUND' "
            "RETURNING id",
            (status, self.business_id, provider_message_id),
        ).fetchone()
        return row is not None

    def insert_agent_run(
        self,
        run_id: UUID,
        message_id: UUID,
        active_agent: str | None,
        deadline: datetime,
        metadata: dict[str, Any],
        *,
        mode: str = "SINGLE",
        routing_confidence: str = "UNKNOWN",
        reason_code: str = "CHANNEL_INBOUND",
    ) -> None:
        self._connection.execute(
            "INSERT INTO agent_runs(business_id,id,message_id,mode,status,active_agent,"
            "resume_revision,step_count,handoff_count,retry_count,deadline,budget_state,"
            "execution_metadata,routing_confidence,reason_code,updated_at) "
            "VALUES (%s,%s,%s,%s,'RUNNING',%s,0,0,0,0,%s,'{}'::jsonb,%s,%s,%s,now())",
            (
                self.business_id,
                run_id,
                message_id,
                mode,
                active_agent,
                deadline,
                Jsonb(metadata),
                routing_confidence,
                reason_code,
            ),
        )

    def set_run_active_agent(self, run_id: UUID, active_agent: str) -> None:
        """Trusted orchestration code names the specialist that may act next in the run."""
        self._connection.execute(
            "UPDATE agent_runs SET active_agent=%s,version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s AND status='RUNNING'",
            (active_agent, self.business_id, run_id),
        )

    def update_agent_run(
        self,
        run_id: UUID,
        *,
        status: str,
        active_agent: str | None,
        metadata: dict[str, Any],
        step_count: int,
        handoff_count: int,
        reason_code: str,
        routing_confidence: str | None = None,
    ) -> None:
        self._connection.execute(
            "UPDATE agent_runs SET status=%s,active_agent=%s,execution_metadata=%s,"
            "step_count=%s,handoff_count=%s,reason_code=%s,"
            "routing_confidence=COALESCE(%s,routing_confidence),version=version+1,updated_at=now() "
            "WHERE business_id=%s AND id=%s",
            (
                status,
                active_agent,
                Jsonb(metadata),
                step_count,
                handoff_count,
                reason_code,
                routing_confidence,
                self.business_id,
                run_id,
            ),
        )

    def latest_run_for_conversation(self, conversation_id: UUID) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT r.id,r.status,r.active_agent,r.execution_metadata FROM agent_runs r "
            "JOIN messages m ON m.business_id=r.business_id AND m.id=r.message_id "
            "WHERE r.business_id=%s AND m.conversation_id=%s "
            "AND m.created_at > COALESCE(("
            "  SELECT MAX(a.created_at) FROM audit_logs a "
            "  WHERE a.business_id=r.business_id AND a.resource_type='conversation' "
            "  AND a.resource_id=m.conversation_id AND a.event_type='STAFF_CONVERSATION_CLEARED'"
            "), '-infinity'::timestamptz) "
            "ORDER BY r.created_at DESC LIMIT 1",
            (self.business_id, conversation_id),
        ).fetchone()

    def list_conversations(
        self, limit: int, status: str | None = None, operator_id: UUID | None = None
    ) -> list[dict[str, Any]]:
        """Staff inbox rows: newest first, with the last message and the latest run."""
        return self._connection.execute(
            "SELECT c.id,c.customer_id,c.identity_id,c.status,c.version,c.created_at,c.updated_at,"  # noqa: S608 - only a constant
            "cu.display_name AS customer_name,ci.channel,"
            "lm.body AS last_body,lm.direction AS last_direction,lm.created_at AS last_at,"
            "r.status AS run_status,r.active_agent,r.reason_code "
            "FROM conversations c "
            "LEFT JOIN customers cu ON cu.business_id=c.business_id AND cu.id=c.customer_id "
            "LEFT JOIN customer_identities ci ON ci.business_id=c.business_id "
            "AND ci.id=c.identity_id "
            "LEFT JOIN LATERAL ("
            "  SELECT MAX(a.created_at) AS cleared_at FROM audit_logs a "
            "  WHERE a.business_id=c.business_id AND a.resource_type='conversation' "
            "  AND a.resource_id=c.id AND a.event_type='STAFF_CONVERSATION_CLEARED'"
            ") cl ON true "
            "LEFT JOIN LATERAL (SELECT body,direction,created_at FROM messages m "
            "WHERE m.business_id=c.business_id AND m.conversation_id=c.id "
            "AND m.created_at > COALESCE(cl.cleared_at, '-infinity'::timestamptz) "
            "ORDER BY m.created_at DESC,m.id DESC LIMIT 1) lm ON true "
            "LEFT JOIN LATERAL (SELECT ar.status,ar.active_agent,ar.reason_code FROM agent_runs ar "
            "JOIN messages m ON m.business_id=ar.business_id AND m.id=ar.message_id "
            "WHERE ar.business_id=c.business_id AND m.conversation_id=c.id "
            "AND m.created_at > COALESCE(cl.cleared_at, '-infinity'::timestamptz) "
            "ORDER BY ar.created_at DESC LIMIT 1) r ON true "
            "WHERE c.business_id=%s AND c.customer_id IS NOT NULL "
            "AND (%s::text IS NULL OR c.status=%s) "
            f"AND {_ASSIGNED.format(customer='c.customer_id')} "
            "ORDER BY COALESCE(lm.created_at,c.updated_at) DESC,c.id DESC LIMIT %s",
            (self.business_id, status, status, *self._assigned(operator_id), limit),
        ).fetchall()

    def get_conversation_detail(self, conversation_id: UUID) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT c.id,c.customer_id,c.identity_id,c.status,c.version,c.created_at,c.updated_at,"
            "cu.display_name AS customer_name,ci.channel,ci.external_user_id "
            "FROM conversations c "
            "LEFT JOIN customers cu ON cu.business_id=c.business_id AND cu.id=c.customer_id "
            "LEFT JOIN customer_identities ci ON ci.business_id=c.business_id "
            "AND ci.id=c.identity_id "
            "WHERE c.business_id=%s AND c.id=%s",
            (self.business_id, conversation_id),
        ).fetchone()

    def catalog(
        self,
        limit: int,
        offset: int = 0,
        query: str | None = None,
        stock: str | None = None,
        product_id: UUID | None = None,
        low_stock_max: int = LOW_STOCK_MAX,
    ) -> list[dict[str, Any]]:
        """Products with their stock, by name. ``stock`` keeps products on sale that ran
        OUT or are running LOW; a product without a stock record is neither."""
        where, params = self._catalog_filter(query, product_id)
        level = {
            None: "true",
            "OUT": "p.active AND i.available_qty=0",
            "LOW": "p.active AND i.available_qty>0 AND i.available_qty<=%s",
        }[stock]
        return self._connection.execute(
            "SELECT p.id,p.sku,p.name,p.unit_price,p.currency,p.active,p.version,"
            "i.available_qty,i.reserved_qty,i.updated_at AS observed_at "
            f"{where} AND {level} ORDER BY p.name,p.id LIMIT %s OFFSET %s",
            (*params, *((low_stock_max,) if stock == "LOW" else ()), limit, offset),
        ).fetchall()

    def catalog_counts(
        self,
        query: str | None = None,
        product_id: UUID | None = None,
        low_stock_max: int = LOW_STOCK_MAX,
    ) -> dict[str, int]:
        where, params = self._catalog_filter(query, product_id)
        row = self._connection.execute(
            'SELECT count(*) AS "all",'
            "count(*) FILTER (WHERE p.active AND i.available_qty>0 AND i.available_qty<=%s) AS low,"
            f'count(*) FILTER (WHERE p.active AND i.available_qty=0) AS "out" {where}',
            (low_stock_max, *params),
        ).fetchone()
        return dict(row) if row else {"all": 0, "low": 0, "out": 0}

    def _catalog_filter(
        self, query: str | None, product_id: UUID | None
    ) -> tuple[str, tuple[Any, ...]]:
        """FROM and WHERE of the catalog; words match as in search_products."""
        q = query.strip() if query and query.strip() else None
        return (
            "FROM products p LEFT JOIN inventory i ON i.business_id=p.business_id "
            "AND i.product_id=p.id WHERE p.business_id=%s "
            "AND (%s::uuid IS NULL OR p.id=%s::uuid) "
            "AND (%s::text IS NULL OR strpos(lower(p.sku),lower(%s))>0 "
            "  OR NOT EXISTS (SELECT 1 FROM unnest(%s::text[]) AS w(word) "
            "    WHERE strpos(lower(p.name),w.word)=0))",
            (self.business_id, product_id, product_id, q, q, search_words(q)),
        )

    def available_quantities(self, product_ids: Sequence[UUID]) -> dict[UUID, Decimal]:
        """Free stock of the given products; one without a stock record is left out."""
        if not product_ids:
            return {}
        rows = self._connection.execute(
            "SELECT product_id,available_qty FROM inventory "
            "WHERE business_id=%s AND product_id = ANY(%s::uuid[])",
            (self.business_id, list(product_ids)),
        ).fetchall()
        return {row["product_id"]: row["available_qty"] for row in rows}

    def list_active_products(self, limit: int = 50) -> list[Product]:
        rows = self._connection.execute(
            "SELECT business_id,id,sku,name,unit_price,currency,active,version "
            "FROM products WHERE business_id=%s AND active=true ORDER BY name,id LIMIT %s",
            (self.business_id, limit),
        ).fetchall()
        return [self._product(row) for row in rows]

    def list_customers(
        self, limit: int, query: str | None = None, offset: int = 0
    ) -> list[dict[str, Any]]:
        q = query.strip() if query and query.strip() else None
        return self._connection.execute(
            "SELECT cu.id,cu.display_name,cu.version,cu.created_at,cu.updated_at,"
            "ci.channel,ci.external_user_id,"
            "(SELECT COUNT(*) FROM conversations c "
            "WHERE c.business_id=cu.business_id AND c.customer_id=cu.id) AS conversation_count,"
            "(SELECT COUNT(*) FROM orders o "
            "WHERE o.business_id=cu.business_id AND o.customer_id=cu.id) AS order_count "
            "FROM customers cu "
            "LEFT JOIN LATERAL ("
            "  SELECT channel,external_user_id FROM customer_identities ci "
            "  WHERE ci.business_id=cu.business_id AND ci.customer_id=cu.id "
            "  ORDER BY ci.created_at DESC LIMIT 1"
            ") ci ON true "
            "WHERE cu.business_id=%s "
            "AND (%s::text IS NULL OR strpos(lower(coalesce(cu.display_name,'')),lower(%s))>0 "
            "  OR strpos(lower(coalesce(ci.external_user_id,'')),lower(%s))>0 "
            "  OR strpos(lower(cu.id::text),lower(%s))>0) "
            "ORDER BY cu.updated_at DESC,cu.id DESC LIMIT %s OFFSET %s",
            (self.business_id, q, q, q, q, limit, offset),
        ).fetchall()

    def get_customer_primary_identity(self, customer_id: UUID) -> dict[str, Any] | None:
        return self._connection.execute(
            "SELECT id,channel,external_user_id,link_method FROM customer_identities "
            "WHERE business_id=%s AND customer_id=%s ORDER BY created_at DESC LIMIT 1",
            (self.business_id, customer_id),
        ).fetchone()

    def list_customer_conversations(
        self, customer_id: UUID, limit: int = 50
    ) -> list[dict[str, Any]]:
        return self._connection.execute(
            "SELECT c.id,c.customer_id,c.identity_id,c.status,c.version,c.created_at,c.updated_at,"
            "cu.display_name AS customer_name,ci.channel,"
            "lm.body AS last_body,lm.direction AS last_direction,lm.created_at AS last_at,"
            "r.status AS run_status,r.active_agent,r.reason_code "
            "FROM conversations c "
            "LEFT JOIN customers cu ON cu.business_id=c.business_id AND cu.id=c.customer_id "
            "LEFT JOIN customer_identities ci ON ci.business_id=c.business_id "
            "AND ci.id=c.identity_id "
            "LEFT JOIN LATERAL ("
            "  SELECT MAX(a.created_at) AS cleared_at FROM audit_logs a "
            "  WHERE a.business_id=c.business_id AND a.resource_type='conversation' "
            "  AND a.resource_id=c.id AND a.event_type='STAFF_CONVERSATION_CLEARED'"
            ") cl ON true "
            "LEFT JOIN LATERAL (SELECT body,direction,created_at FROM messages m "
            "WHERE m.business_id=c.business_id AND m.conversation_id=c.id "
            "AND m.created_at > COALESCE(cl.cleared_at, '-infinity'::timestamptz) "
            "ORDER BY m.created_at DESC,m.id DESC LIMIT 1) lm ON true "
            "LEFT JOIN LATERAL (SELECT ar.status,ar.active_agent,ar.reason_code FROM agent_runs ar "
            "JOIN messages m ON m.business_id=ar.business_id AND m.id=ar.message_id "
            "WHERE ar.business_id=c.business_id AND m.conversation_id=c.id "
            "AND m.created_at > COALESCE(cl.cleared_at, '-infinity'::timestamptz) "
            "ORDER BY ar.created_at DESC LIMIT 1) r ON true "
            "WHERE c.business_id=%s AND c.customer_id=%s "
            "ORDER BY COALESCE(lm.created_at,c.updated_at) DESC,c.id DESC LIMIT %s",
            (self.business_id, customer_id, limit),
        ).fetchall()

    def list_orders(
        self,
        limit: int,
        status: str | None = None,
        query: str | None = None,
        customer_id: UUID | None = None,
        offset: int = 0,
        operator_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        q = query.strip() if query and query.strip() else None
        words = search_words(q)
        return self._connection.execute(
            # The page of orders is picked first; totals and item names are then summed for
            # those rows only, not for every order of the shop (seconds on a long history).
            "SELECT o.id,o.customer_id,o.status,o.currency,o.version,o.created_at,o.updated_at,"  # noqa: S608 - only a constant
            "o.delivery_reference,o.customer_name,o.channel,o.external_user_id,"
            "COALESCE(agg.total_amount, 0::numeric(18,4)) AS total_amount,"
            "COALESCE(agg.total_qty, 0::numeric(18,4)) AS total_qty,"
            "COALESCE(agg.reserved_qty, 0::numeric(18,4)) AS reserved_qty,"
            "COALESCE(agg.item_summary, '') AS item_summary "
            "FROM (SELECT o.id,o.business_id,o.customer_id,o.status,o.currency,o.version,"
            "o.created_at,o.updated_at,o.delivery_reference,cu.display_name AS customer_name,"
            "ci.channel,ci.external_user_id "
            "FROM orders o "
            "LEFT JOIN customers cu ON cu.business_id=o.business_id AND cu.id=o.customer_id "
            "LEFT JOIN LATERAL ("
            "  SELECT channel,external_user_id FROM customer_identities ci "
            "  WHERE ci.business_id=o.business_id AND ci.customer_id=o.customer_id "
            "  ORDER BY ci.created_at DESC LIMIT 1"
            ") ci ON true "
            "WHERE o.business_id=%s "
            "AND (%s::text IS NULL OR o.status=%s) "
            "AND (%s::uuid IS NULL OR o.customer_id=%s::uuid) "
            f"AND {_ASSIGNED.format(customer='o.customer_id')} "
            "AND (%s::text IS NULL OR strpos(lower(o.id::text),lower(%s))>0 "
            "  OR lower(coalesce(o.delivery_reference,''))=lower(%s) "
            "  OR strpos(lower(coalesce(cu.display_name,'')),lower(%s))>0 "
            "  OR strpos(lower(coalesce(ci.external_user_id,'')),lower(%s))>0 "
            "  OR EXISTS (SELECT 1 FROM order_items si JOIN products sp "
            "    ON sp.business_id=si.business_id AND sp.id=si.product_id "
            "    WHERE si.business_id=o.business_id AND si.order_id=o.id "
            "    AND NOT EXISTS (SELECT 1 FROM unnest(%s::text[]) AS w(word) "
            "      WHERE strpos(lower(sp.name),w.word)=0))) "
            "ORDER BY o.created_at DESC,o.id DESC LIMIT %s OFFSET %s) o "
            "LEFT JOIN LATERAL ("
            "  SELECT SUM(oi.quantity * oi.unit_price)::numeric(18,4) AS total_amount,"
            "         SUM(oi.quantity)::numeric(18,4) AS total_qty,"
            "         SUM(oi.reserved_qty)::numeric(18,4) AS reserved_qty,"
            "         string_agg(COALESCE(p.name, oi.product_id::text) || "
            "           CASE WHEN oi.quantity = 1 THEN '' ELSE ' × ' || "
            "           trim(trailing '.' from trim(trailing '0' from oi.quantity::text)) END, "
            "           ', ' ORDER BY oi.id) AS item_summary "
            "  FROM order_items oi "
            "  LEFT JOIN products p ON p.business_id=oi.business_id AND p.id=oi.product_id "
            "  WHERE oi.business_id=o.business_id AND oi.order_id=o.id"
            ") agg ON true "
            "ORDER BY o.created_at DESC,o.id DESC",
            (
                self.business_id,
                status,
                status,
                customer_id,
                customer_id,
                *self._assigned(operator_id),
                q,
                q,
                q,
                q,
                q,
                words,
                limit,
                offset,
            ),
        ).fetchall()

    def list_conversation_runs(self, conversation_id: UUID, limit: int) -> list[dict[str, Any]]:
        return self._connection.execute(
            "SELECT r.id,r.message_id,r.status,r.active_agent,r.reason_code,r.handoff_count,"
            "r.mode,r.routing_confidence,r.execution_metadata,r.created_at FROM agent_runs r "
            "JOIN messages m ON m.business_id=r.business_id AND m.id=r.message_id "
            "WHERE r.business_id=%s AND m.conversation_id=%s "
            "AND m.created_at > COALESCE(("
            "  SELECT MAX(a.created_at) FROM audit_logs a "
            "  WHERE a.business_id=r.business_id AND a.resource_type='conversation' "
            "  AND a.resource_id=m.conversation_id AND a.event_type='STAFF_CONVERSATION_CLEARED'"
            "), '-infinity'::timestamptz) "
            "ORDER BY r.created_at DESC LIMIT %s",
            (self.business_id, conversation_id, limit),
        ).fetchall()

    def get_business_name(self) -> str | None:
        row = self._connection.execute(
            "SELECT name FROM businesses WHERE id=%s", (self.business_id,)
        ).fetchone()
        return str(row["name"]) if row and row["name"] else None

    def get_business_profile(self) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT id,name,timezone,version FROM businesses WHERE id=%s", (self.business_id,)
        ).fetchone()
        return dict(row) if row else None

    def rename_business(
        self, name: str, expected_version: int, actor_scope: str, correlation_id: UUID
    ) -> dict[str, Any] | None:
        """Rename the current business if it is still at the expected version; audited."""
        row = self._connection.execute(
            "UPDATE businesses SET name=%s, version=version+1, updated_at=now() "
            "WHERE id=%s AND version=%s RETURNING id,name,timezone,version",
            (name, self.business_id, expected_version),
        ).fetchone()
        if row is None:
            return None
        self._connection.execute(
            "INSERT INTO audit_logs(business_id,id,correlation_id,actor_scope,event_type,"
            "resource_type,resource_id,detail) "
            "VALUES (%s,gen_random_uuid(),%s,%s,'BUSINESS_RENAMED','BUSINESS',%s,%s)",
            (self.business_id, correlation_id, actor_scope, self.business_id, Jsonb({})),
        )
        return dict(row)

    def get_business_configuration(self) -> tuple[str, int] | None:
        row = self._connection.execute(
            "SELECT configuration_version,version FROM businesses WHERE id=%s",
            (self.business_id,),
        ).fetchone()
        return (row["configuration_version"], row["version"]) if row else None

    def sales_report_rows(
        self,
        start: datetime,
        end: datetime,
        granularity: str,
        product_id: UUID | None,
    ) -> Sequence[dict[str, Any]]:
        # Granularity is validated against this allowlist before interpolation.
        bucket = {"DAY": "day", "WEEK": "week", "MONTH": "month"}[granularity]
        return self._connection.execute(
            "SELECT date_trunc(%s, o.created_at AT TIME ZONE b.timezone) AS period, "
            "o.currency, round(SUM(i.quantity), 4) AS units, "
            "round(SUM(i.quantity*i.unit_price), 4) AS value "
            "FROM orders o JOIN businesses b ON b.id=o.business_id "
            "JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
            "WHERE o.business_id=%s AND i.business_id=%s AND o.status='CONFIRMED' "
            "AND o.created_at >= %s AND o.created_at < %s "
            "AND (%s::uuid IS NULL OR i.product_id=%s::uuid) "
            "GROUP BY period,o.currency ORDER BY period,o.currency",
            (bucket, self.business_id, self.business_id, start, end, product_id, product_id),
        ).fetchall()

    def owner_dashboard_integration(self) -> UUID:
        """The internal source for questions the owner types on the dashboard (not a messenger).

        Inbound messages must name their integration; this one is MOCK, never sends anything
        and is hidden from the Channels screen.
        """
        integration_id = uuid5(self.business_id, "owner-dashboard")
        self._connection.execute(
            "INSERT INTO integrations(business_id,id,channel,provider_account_id,"
            "secret_reference,mode,enabled,updated_at) "
            "VALUES (%s,%s,'OWNER_DASHBOARD',%s,'none','MOCK',true,now()) "
            "ON CONFLICT (business_id,id) DO NOTHING",
            (self.business_id, integration_id, f"owner-dashboard:{self.business_id}"),
        )
        return integration_id

    def last_confirmed_sale_day(self) -> date | None:
        """The latest local day with a confirmed order: where the sales history ends."""
        row = self._connection.execute(
            "SELECT max((o.created_at AT TIME ZONE b.timezone)::date) AS day "
            "FROM orders o JOIN businesses b ON b.id=o.business_id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED'",
            (self.business_id,),
        ).fetchone()
        return row["day"] if row else None

    def forecast_sales_rows(
        self, first: date | None, last: date | None
    ) -> Sequence[dict[str, Any]]:
        """Confirmed order lines by local day and product, for training and forecasting."""
        return self._connection.execute(
            "SELECT (o.created_at AT TIME ZONE b.timezone)::date AS day, "
            "i.product_id, p.name, SUM(i.quantity) AS quantity, "
            "SUM(i.quantity*i.unit_price) AS value, o.currency "
            "FROM orders o JOIN businesses b ON b.id=o.business_id "
            "JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
            "JOIN products p ON p.business_id=i.business_id AND p.id=i.product_id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED' "
            "AND (%s::date IS NULL OR (o.created_at AT TIME ZONE b.timezone)::date >= %s::date) "
            "AND (%s::date IS NULL OR (o.created_at AT TIME ZONE b.timezone)::date <= %s::date) "
            "GROUP BY day, i.product_id, p.name, o.currency ORDER BY day",
            (self.business_id, first, first, last, last),
        ).fetchall()

    def sales_breakdown(self, start: datetime, end: datetime, limit: int) -> dict[str, Any]:
        """Order count, items sold and the best-selling models for a period. Every size and
        colour is its own product, so the products are added up by model here."""
        totals = self._connection.execute(
            "SELECT count(DISTINCT o.id) AS orders, round(COALESCE(SUM(i.quantity),0),4) AS units, "
            "round(COALESCE(SUM(i.quantity*i.unit_price),0),4) AS value "
            "FROM orders o JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED' "
            "AND o.created_at >= %s AND o.created_at < %s",
            (self.business_id, start, end),
        ).fetchone()
        products = self._connection.execute(
            "SELECT p.name, round(SUM(i.quantity),4) AS units, "
            "round(SUM(i.quantity*i.unit_price),4) AS value "
            "FROM orders o JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
            "JOIN products p ON p.business_id=i.business_id AND p.id=i.product_id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED' "
            "AND o.created_at >= %s AND o.created_at < %s GROUP BY p.name",
            (self.business_id, start, end),
        ).fetchall()
        models: dict[str, dict[str, Any]] = {}
        for row in products:
            name = product_model(row["name"])
            model = models.setdefault(
                name, {"model": name, "units": Decimal(0), "value": Decimal(0)}
            )
            model["units"] += row["units"]
            model["value"] += row["value"]
        ranked = sorted(models.values(), key=lambda model: (-model["value"], model["model"]))
        return {
            "orders": totals["orders"] if totals else 0,
            "units": totals["units"] if totals else 0,
            "value": totals["value"] if totals else 0,
            "top_models": ranked[:limit],
        }

    @staticmethod
    def _product(row: dict[str, Any]) -> Product:
        return Product(
            business_id=row["business_id"],
            id=row["id"],
            sku=row["sku"],
            name=row["name"],
            price=Money(row["unit_price"], row["currency"]),
            active=row["active"],
            version=row["version"],
        )

    @staticmethod
    def _inventory(row: dict[str, Any]) -> Inventory:
        return Inventory(**row)
