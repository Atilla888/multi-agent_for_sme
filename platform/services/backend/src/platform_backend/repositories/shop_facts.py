"""Shop-wide figures for the owner's assistant. Read only, always for one tenant."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg


class ShopFacts:
    def __init__(self, connection: psycopg.Connection[Any], business_id: UUID) -> None:
        self._connection = connection
        self.business_id = business_id

    def sales_by_day(self) -> list[dict[str, Any]]:
        """Confirmed sales of every local day that has any, oldest first, per currency."""
        return self._connection.execute(
            "SELECT (o.created_at AT TIME ZONE b.timezone)::date AS day, o.currency, "
            "count(DISTINCT o.id) AS orders, SUM(i.quantity) AS units, "
            "SUM(i.quantity*i.unit_price) AS value "
            "FROM orders o JOIN businesses b ON b.id=o.business_id "
            "JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
            "WHERE o.business_id=%s AND o.status='CONFIRMED' "
            "GROUP BY day, o.currency ORDER BY day",
            (self.business_id,),
        ).fetchall()

    def orders_by_status(self) -> dict[str, int]:
        rows = self._connection.execute(
            "SELECT status, count(*) AS n FROM orders WHERE business_id=%s GROUP BY status",
            (self.business_id,),
        ).fetchall()
        return {row["status"]: int(row["n"]) for row in rows}

    def products_with_stock(self, sold_since: datetime | None) -> list[dict[str, Any]]:
        """Every product with its stock (null when never recorded) and recent confirmed sales."""
        return self._connection.execute(
            "SELECT p.id, p.name, p.active, i.available_qty, i.reserved_qty, "
            "COALESCE(s.units, 0) AS sold "
            "FROM products p LEFT JOIN inventory i ON i.business_id=p.business_id "
            "AND i.product_id=p.id "
            "LEFT JOIN (SELECT oi.product_id, SUM(oi.quantity) AS units FROM orders o "
            "  JOIN order_items oi ON oi.business_id=o.business_id AND oi.order_id=o.id "
            "  WHERE o.business_id=%s AND o.status='CONFIRMED' AND o.created_at >= %s "
            "  GROUP BY oi.product_id) s ON s.product_id=p.id "
            "WHERE p.business_id=%s ORDER BY p.name, p.id",
            (self.business_id, sold_since or datetime.max, self.business_id),
        ).fetchall()

    def customer_counts(self) -> dict[str, int]:
        row = self._connection.execute(
            "SELECT (SELECT count(*) FROM customers WHERE business_id=%s) AS customers, "
            "count(*) AS buyers, count(*) FILTER (WHERE n > 1) AS repeat_buyers "
            "FROM (SELECT count(*) AS n FROM orders WHERE business_id=%s "
            "  AND status='CONFIRMED' GROUP BY customer_id) bought",
            (self.business_id, self.business_id),
        ).fetchone()
        return {key: int(value) for key, value in row.items()} if row else {}

    def conversations_by_status(self) -> dict[str, int]:
        rows = self._connection.execute(
            "SELECT status, count(*) AS n FROM conversations "
            "WHERE business_id=%s AND customer_id IS NOT NULL GROUP BY status",
            (self.business_id,),
        ).fetchall()
        return {row["status"]: int(row["n"]) for row in rows}

    def orders_numbered(self, numbers: Sequence[str]) -> list[UUID]:
        """Orders whose own number is one of these, whatever the case."""
        if not numbers:
            return []
        rows = self._connection.execute(
            "SELECT id FROM orders WHERE business_id=%s "
            "AND lower(delivery_reference) = ANY(%s::text[]) ORDER BY created_at DESC LIMIT 3",
            (self.business_id, [number.lower() for number in numbers]),
        ).fetchall()
        return [row["id"] for row in rows]

    def rule_titles(self) -> list[dict[str, Any]]:
        """Published shop rules: the question each one answers."""
        return self._connection.execute(
            "SELECT id, title FROM documents WHERE business_id=%s "
            "AND published_version_id IS NOT NULL AND revoked_at IS NULL ORDER BY created_at",
            (self.business_id,),
        ).fetchall()

    def rule_chunks(self, document_id: UUID, limit: int) -> list[str]:
        """The published text of a rule as indexed; neighbouring pieces overlap."""
        rows = self._connection.execute(
            "SELECT e.chunk_text FROM embeddings e JOIN documents d "
            "ON d.business_id=e.business_id AND d.id=e.document_id "
            "AND d.published_version_id=e.document_version_id "
            "WHERE e.business_id=%s AND d.id=%s AND d.revoked_at IS NULL "
            "ORDER BY e.chunk_index LIMIT %s",
            (self.business_id, document_id, limit),
        ).fetchall()
        return [str(row["chunk_text"]) for row in rows]

    def owner_thread(self, conversation_id: UUID, limit: int) -> list[dict[str, Any]]:
        """The last answered questions of an owner's chat, oldest first, each with its answer
        and the screen it was asked on. Pairs share a correlation ID."""
        rows = self._connection.execute(
            "SELECT q.body AS question, a.body AS answer, r.execution_metadata AS metadata "
            "FROM messages q JOIN agent_runs r ON r.business_id=q.business_id "
            "AND r.message_id=q.id "
            "JOIN messages a ON a.business_id=q.business_id "
            "AND a.conversation_id=q.conversation_id AND a.correlation_id=q.correlation_id "
            "AND a.direction='OUTBOUND' "
            "WHERE q.business_id=%s AND q.conversation_id=%s AND q.direction='INBOUND' "
            "ORDER BY q.created_at DESC, q.id DESC LIMIT %s",
            (self.business_id, conversation_id, limit),
        ).fetchall()
        return list(reversed(rows))
