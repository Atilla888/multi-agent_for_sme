"""Bench environment: a template database of the sneaker store, restored per scenario.

The template is built once (schema migrations, dataset import, RAG documents, owner and web
integration). Each scenario runs on a fresh copy (CREATE DATABASE ... TEMPLATE), so every
configuration starts from the identical initial state.
"""

import csv
import os
import subprocess  # noqa: S404 - fixed argv for migrations, no shell
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid5

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from platform_backend.agents.runtime import ExecutorPort
from platform_backend.demo.import_sneaker_store import CSV_TABLES, DOCUMENT_TITLES, copy_csv
from platform_backend.domain.context import (
    ExecutionContext,
    PrincipalContext,
    PrincipalKind,
    StaffRole,
)
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.evaluation.scenario import REFERENCE, Scenario, StateCheck
from platform_backend.evaluation.scoring import StateResult, ToolCallRecord
from platform_backend.knowledge.contracts import KnowledgeCode, KnowledgeFailure
from platform_backend.knowledge.embedding import LocalFastEmbed
from platform_backend.knowledge.service import KnowledgeContextProvider, KnowledgeService
from platform_backend.orchestration.router import SenderRole
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.tools.contracts import ToolResult

BENCH_NS = UUID("b3c1e7a2-5d0f-4c1e-9a77-000000000b3c")
OWNER_USER_ID = uuid5(BENCH_NS, "owner-user")
WEB_INTEGRATION_ID = uuid5(BENCH_NS, "web-integration")
OWNER_ISSUER = "https://bench.local/realms/bench"


@dataclass(frozen=True)
class DatabaseSettings:
    host: str = "127.0.0.1"
    port: int = 55432
    migrator_user: str = "bench_migrator"
    migrator_password: str = "bench-local-only"  # noqa: S105 - local bench container
    runtime_user: str = "bench_runtime"
    runtime_password: str = "bench-runtime-local"  # noqa: S105 - local bench container
    template: str = "bench_template"

    @classmethod
    def from_environment(cls) -> "DatabaseSettings":
        return cls(
            host=os.getenv("BENCH_DB_HOST", cls.host),
            port=int(os.getenv("BENCH_DB_PORT", str(cls.port))),
            migrator_user=os.getenv("BENCH_DB_MIGRATOR_USER", cls.migrator_user),
            migrator_password=os.getenv("BENCH_DB_MIGRATOR_PASSWORD", cls.migrator_password),
            runtime_user=os.getenv("BENCH_DB_RUNTIME_USER", cls.runtime_user),
            runtime_password=os.getenv("BENCH_DB_RUNTIME_PASSWORD", cls.runtime_password),
        )

    def url(self, database: str, *, runtime: bool = False) -> str:
        user, password = (
            (self.runtime_user, self.runtime_password)
            if runtime
            else (self.migrator_user, self.migrator_password)
        )
        return f"postgresql://{quote(user)}:{quote(password)}@{self.host}:{self.port}/{database}"


class LocalDirectoryStore:
    """PrivateObjectStore on the local disk, for the bench's RAG documents only."""

    bucket = "bench-local"

    def __init__(self, root: Path) -> None:
        self._root = root
        root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if self._root.resolve() not in path.parents:
            raise KnowledgeFailure(KnowledgeCode.OBJECT_UNAVAILABLE, "Invalid object key")
        return path

    def put(self, key: str, data: bytes, media_type: str) -> str | None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return None

    def read_verified(self, key: str, size: int) -> bytes:
        data = self._path(key).read_bytes()
        if len(data) != size:
            raise KnowledgeFailure(KnowledgeCode.OBJECT_INTEGRITY, "Object size mismatch")
        return data


class BenchDelivery:
    """Deterministic courier stub: statuses come from the scenario fixture."""

    def __init__(self) -> None:
        self.statuses: dict[UUID, str] = {}

    def lookup(self, business_id: UUID, order_id: UUID, reference: str) -> dict[str, Any]:
        status = self.statuses.get(order_id)
        if status is None:
            raise DomainFailure(
                ErrorCode.DEPENDENCY_UNAVAILABLE,
                "Delivery provider has no record",
                detail="DELIVERY_STATUS_UNKNOWN",
            )
        return {
            "availability": "AVAILABLE",
            "provider_status": status,
            "observed_at": datetime.now(UTC).isoformat(),
            "delivery_reference": reference,
        }


class RecordingExecutor:
    """Records every call that reaches the executor: A_i of formula 1.1."""

    def __init__(self, inner: ExecutorPort) -> None:
        self._inner = inner
        self.calls: list[ToolCallRecord] = []
        self.turn = 1

    def execute(
        self, tool_name: str, payload: dict[str, Any], context: ExecutionContext
    ) -> ToolResult:
        result = self._inner.execute(tool_name, payload, context)
        self.calls.append(
            ToolCallRecord(
                tool_name,
                dict(payload),
                context.agent_role.value,
                result.status.value,
                result.error.code if result.error else None,
                self.turn,
            )
        )
        return result


@dataclass
class PreparedScenario:
    database: PostgresDatabase
    business_id: UUID
    refs: dict[str, str]
    sender_principal: PrincipalContext
    sender_role: SenderRole
    conversation_id: UUID
    integration_id: UUID
    started_at: datetime
    delivery: dict[UUID, str] = field(default_factory=dict)


class BenchEnvironment:
    def __init__(self, settings: DatabaseSettings, platform_root: Path, data_dir: Path) -> None:
        self.settings = settings
        self.platform_root = platform_root
        self.data_dir = data_dir
        self.cache_dir = platform_root / ".bench-cache"

    # ---- template -------------------------------------------------------------------

    def _admin(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.settings.url("postgres"), autocommit=True)

    def template_exists(self) -> bool:
        with self._admin() as connection:
            row = connection.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (self.settings.template,)
            ).fetchone()
        return row is not None

    def build_template(self, *, with_documents: bool = True) -> dict[str, int]:
        template = self.settings.template
        with self._admin() as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(template))
            )
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(template)))
        env = {
            **os.environ,
            "MIGRATOR_DATABASE_URL": self.settings.url(template),
            "POSTGRES_DB": template,
            "POSTGRES_MIGRATOR_USER": self.settings.migrator_user,
            "POSTGRES_RUNTIME_USER": self.settings.runtime_user,
            "POSTGRES_RUNTIME_PASSWORD": self.settings.runtime_password,
        }
        for argv in (
            [sys.executable, "-m", "platform_backend.infrastructure.bootstrap"],
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(self.platform_root / "infra/migrations/alembic.ini"),
                "upgrade",
                "head",
            ],
        ):
            subprocess.run(argv, env=env, check=True, cwd=self.platform_root)  # noqa: S603
        business_id = self._business_id()
        counts: dict[str, int] = {}
        with psycopg.connect(self.settings.url(template)) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO businesses(id,name,timezone,configuration_version,updated_at) "
                    "VALUES (%s,'Sneaker Shop Almaty (bench)','Asia/Almaty','1',now())",
                    (business_id,),
                )
                cursor.execute(
                    "INSERT INTO app_users(id,issuer,subject,updated_at) VALUES (%s,%s,%s,now())",
                    (OWNER_USER_ID, OWNER_ISSUER, "bench-owner"),
                )
                cursor.execute(
                    "INSERT INTO business_memberships(business_id,id,user_id,role,updated_at) "
                    "VALUES (%s,%s,%s,'OWNER',now())",
                    (business_id, uuid5(BENCH_NS, "owner-membership"), OWNER_USER_ID),
                )
                cursor.execute(
                    "INSERT INTO integrations(business_id,id,channel,provider_account_id,"
                    "secret_reference,mode,enabled,updated_at) "
                    "VALUES (%s,%s,'WEB','bench-web','development-only','MOCK',true,now())",
                    (business_id, WEB_INTEGRATION_ID),
                )
                for table, cols in CSV_TABLES:
                    counts[table] = copy_csv(cursor, table, cols, self.data_dir / f"{table}.csv")
            connection.commit()
        if with_documents:
            counts["documents"] = self._ingest_documents(business_id)
        with psycopg.connect(self.settings.url(template), autocommit=True) as connection:
            connection.execute("VACUUM ANALYZE")
        return counts

    def _business_id(self) -> UUID:
        with (self.data_dir / "products.csv").open(encoding="utf-8-sig", newline="") as handle:
            return UUID(next(csv.DictReader(handle))["business_id"])

    def embedding(self) -> LocalFastEmbed:
        return LocalFastEmbed(cache_dir=str(self.cache_dir / "fastembed"))

    def download_embedding_model(self) -> None:
        from fastembed import TextEmbedding

        TextEmbedding(model_name=LocalFastEmbed.model, cache_dir=str(self.cache_dir / "fastembed"))

    def _knowledge(self, database: PostgresDatabase) -> KnowledgeService:
        return KnowledgeService(
            database, LocalDirectoryStore(self.cache_dir / "objects"), self.embedding()
        )

    def _ingest_documents(self, business_id: UUID) -> int:
        self.download_embedding_model()
        database = PostgresDatabase(self.settings.url(self.settings.template, runtime=True))
        service = self._knowledge(database)
        principal = PrincipalContext(
            PrincipalKind.USER, OWNER_USER_ID, business_id, staff_role=StaffRole.OWNER
        )
        published = 0
        for path in sorted((self.data_dir / "documents").glob("*.txt")):
            document_id = service.create_document(
                principal, DOCUMENT_TITLES.get(path.name, path.stem), "CUSTOMER"
            )
            staged = service.stage_version(principal, document_id, path.read_bytes(), "text/plain")
            service.process_version(principal, staged.version_id)
            service.publish(principal, document_id, staged.version_id, expected_document_version=1)
            published += 1
        return published

    def knowledge_provider(self, database: PostgresDatabase) -> KnowledgeContextProvider:
        return KnowledgeContextProvider(self._knowledge(database))

    # ---- per scenario ---------------------------------------------------------------

    def restore(self, work_database: str) -> None:
        with self._admin() as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(work_database)
                )
            )
            connection.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(work_database), sql.Identifier(self.settings.template)
                )
            )

    def prepare(self, scenario: Scenario, work_database: str) -> PreparedScenario:
        """Restore the snapshot, apply the fixture and open the sender's conversation."""
        self.restore(work_database)
        business_id = self._business_id()
        refs: dict[str, str] = {}
        delivery: dict[UUID, str] = {}
        with psycopg.connect(self.settings.url(work_database), row_factory=dict_row) as connection:
            products = self._product_ids(connection, scenario)
            refs.update({f"product:{sku}": str(pid) for sku, pid in products.items()})
            identities: dict[str, UUID] = {}
            for customer in scenario.fixture.customers:
                identity_id = uuid5(customer.id, "identity")
                identities[customer.key] = identity_id
                refs[f"customer:{customer.key}"] = str(customer.id)
                connection.execute(
                    "INSERT INTO customers(business_id,id,display_name,updated_at) "
                    "VALUES (%s,%s,%s,now())",
                    (business_id, customer.id, customer.name),
                )
                connection.execute(
                    "INSERT INTO customer_identities(business_id,id,customer_id,channel,"
                    "external_user_id,link_method,updated_at) "
                    "VALUES (%s,%s,%s,'WEB',%s,'FIRST_CONTACT',now())",
                    (business_id, identity_id, customer.id, f"bench-{customer.id}"),
                )
            customer_ids = {item.key: item.id for item in scenario.fixture.customers}
            for order in scenario.fixture.orders:
                refs[f"order:{order.key}"] = str(order.id)
                if order.delivery_status:
                    delivery[order.id] = order.delivery_status
                connection.execute(
                    "INSERT INTO orders(business_id,id,customer_id,status,currency,"
                    "delivery_reference,created_at,updated_at) "
                    "VALUES (%s,%s,%s,%s,'KZT',%s,now()-make_interval(days=>%s),"
                    "now()-make_interval(days=>%s))",
                    (
                        business_id,
                        order.id,
                        customer_ids[order.customer],
                        order.status,
                        order.delivery_reference,
                        order.days_ago,
                        order.days_ago,
                    ),
                )
                for item in order.items:
                    reserved = item.quantity if order.status == "CONFIRMED" else 0
                    connection.execute(
                        "INSERT INTO order_items(business_id,id,order_id,product_id,quantity,"
                        "reserved_qty,unit_price,updated_at) "
                        "SELECT %s,%s,%s,p.id,%s,%s,p.unit_price,now() FROM products p "
                        "WHERE p.business_id=%s AND p.sku=%s",
                        (
                            business_id,
                            uuid5(order.id, item.sku),
                            order.id,
                            item.quantity,
                            reserved,
                            business_id,
                            item.sku,
                        ),
                    )
            for stock in scenario.fixture.inventory:
                connection.execute(
                    "UPDATE inventory SET available_qty=%s,"
                    "reserved_qty=COALESCE(%s,reserved_qty),version=version+1,updated_at=now() "
                    "WHERE business_id=%s AND product_id=%s",
                    (stock.available_qty, stock.reserved_qty, business_id, products[stock.sku]),
                )
            conversation_id = uuid5(BENCH_NS, f"conversation-{scenario.id}")
            if scenario.sender.role == "customer":
                key = scenario.sender.customer or ""
                customer_id, identity_id = customer_ids[key], identities[key]
                connection.execute(
                    "INSERT INTO conversations(business_id,id,customer_id,identity_id,status,"
                    "updated_at) VALUES (%s,%s,%s,%s,'OPEN',now())",
                    (business_id, conversation_id, customer_id, identity_id),
                )
                principal = PrincipalContext(
                    PrincipalKind.CUSTOMER,
                    identity_id,
                    business_id,
                    customer_id=customer_id,
                    identity_id=identity_id,
                )
                sender_role = SenderRole.CUSTOMER
            else:
                connection.execute(
                    "INSERT INTO conversations(business_id,id,owner_user_id,status,updated_at) "
                    "VALUES (%s,%s,%s,'OPEN',now())",
                    (business_id, conversation_id, OWNER_USER_ID),
                )
                principal = PrincipalContext(
                    PrincipalKind.USER, OWNER_USER_ID, business_id, staff_role=StaffRole.OWNER
                )
                sender_role = SenderRole.OWNER
            row = connection.execute("SELECT now() AS started").fetchone()
            connection.commit()
        started = row["started"] if row else datetime.now(UTC)
        return PreparedScenario(
            PostgresDatabase(self.settings.url(work_database, runtime=True)),
            business_id,
            refs,
            principal,
            sender_role,
            conversation_id,
            WEB_INTEGRATION_ID,
            started,
            delivery,
        )

    @staticmethod
    def _skus(scenario: Scenario) -> set[str]:
        skus = {item.sku for item in scenario.fixture.inventory}
        skus.update(item.sku for order in scenario.fixture.orders for item in order.items)
        for check in scenario.reference.final_state:
            if check.sku:
                skus.add(check.sku)
            skus.update(item.sku for item in check.items or [])
        texts = [scenario.message, *scenario.user_turns.values()]
        texts += [str(call.args) for call in scenario.reference.expected_calls]
        texts += [pattern for fact in scenario.reference.facts for pattern in fact.patterns]
        for text in texts:
            skus.update(key for kind, key in REFERENCE.findall(text) if kind == "product")
        return skus

    def _product_ids(
        self, connection: psycopg.Connection[dict[str, Any]], scenario: Scenario
    ) -> dict[str, UUID]:
        skus = sorted(self._skus(scenario))
        if not skus:
            return {}
        rows = connection.execute(
            "SELECT sku,id FROM products WHERE sku = ANY(%s)", (skus,)
        ).fetchall()
        found = {row["sku"]: row["id"] for row in rows}
        missing = set(skus) - set(found)
        if missing:
            raise ValueError(f"{scenario.id}: unknown SKUs {sorted(missing)}")
        return found

    # ---- final state ----------------------------------------------------------------

    def check_state(
        self, scenario: Scenario, prepared: PreparedScenario, work_database: str
    ) -> list[StateResult]:
        customer_ids = {item.key: item.id for item in scenario.fixture.customers}
        order_ids = {item.key: item.id for item in scenario.fixture.orders}
        results = []
        with psycopg.connect(self.settings.url(work_database), row_factory=dict_row) as connection:
            for check in scenario.reference.final_state:
                results.append(self._check(connection, check, prepared, customer_ids, order_ids))
        return results

    def _check(
        self,
        connection: psycopg.Connection[dict[str, Any]],
        check: StateCheck,
        prepared: PreparedScenario,
        customer_ids: dict[str, UUID],
        order_ids: dict[str, UUID],
    ) -> StateResult:
        if check.kind == "inventory":
            row = connection.execute(
                "SELECT i.available_qty,i.reserved_qty FROM inventory i JOIN products p "
                "ON p.business_id=i.business_id AND p.id=i.product_id WHERE p.sku=%s",
                (check.sku,),
            ).fetchone()
            observed = (
                (Decimal(row["available_qty"]), Decimal(row["reserved_qty"])) if row else None
            )
            passed = observed is not None and (
                (check.available_qty is None or observed[0] == check.available_qty)
                and (check.reserved_qty is None or observed[1] == check.reserved_qty)
            )
            return StateResult(
                f"inventory {check.sku}",
                f"available={check.available_qty} reserved={check.reserved_qty}",
                f"available={observed[0]} reserved={observed[1]}" if observed else "missing",
                passed,
            )
        if check.kind == "order_status":
            order_id = order_ids[check.order or ""]
            row = connection.execute(
                "SELECT status FROM orders WHERE id=%s", (order_id,)
            ).fetchone()
            observed_status = row["status"] if row else "missing"
            return StateResult(
                f"order {check.order} status",
                str(check.status),
                observed_status,
                observed_status == check.status,
            )
        customer = customer_ids[check.customer] if check.customer else None
        rows = connection.execute(
            "SELECT o.id,o.status,p.sku,oi.quantity,oi.reserved_qty FROM orders o "
            "LEFT JOIN order_items oi ON oi.business_id=o.business_id AND oi.order_id=o.id "
            "LEFT JOIN products p ON p.business_id=oi.business_id AND p.id=oi.product_id "
            "WHERE o.created_at >= %s AND (%s::uuid IS NULL OR o.customer_id = %s::uuid) "
            "ORDER BY o.id,p.sku",
            (prepared.started_at, customer, customer),
        ).fetchall()
        orders = {row["id"] for row in rows}
        lines: dict[str, Decimal] = {}
        reserved_all = bool(rows)
        for row in rows:
            if row["sku"] is None:
                continue
            lines[row["sku"]] = lines.get(row["sku"], Decimal(0)) + Decimal(row["quantity"])
            reserved_all &= Decimal(row["reserved_qty"]) == Decimal(row["quantity"])
        passed = len(orders) == check.count
        if check.items is not None:
            expected_lines = {item.sku: Decimal(item.quantity) for item in check.items}
            passed &= lines == expected_lines
        if check.reserved is not None:
            passed &= reserved_all == check.reserved
        return StateResult(
            f"new orders{' of ' + check.customer if check.customer else ''}",
            f"count={check.count} items={check.items} reserved={check.reserved}",
            f"count={len(orders)} items={ {k: str(v) for k, v in lines.items()} } "
            f"reserved={reserved_all}",
            passed,
        )
