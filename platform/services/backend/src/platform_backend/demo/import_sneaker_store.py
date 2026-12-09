"""Import the synthetic sneaker store dataset into PostgreSQL and pgvector.

Usage (inside the backend or db-tests container with MIGRATOR_DATABASE_URL and DATABASE_URL set):

    python -m platform_backend.demo.import_sneaker_store --data-dir /tmp/sneaker_dataset

One-command local run from the repository root: ``make demo-data`` (see scripts/demo_data.sh).

RAG document bytes go to the private S3/R2 store when real ``S3_*`` credentials are set. With
``--object-store memory`` (or ``auto`` and no usable credentials) the bytes are kept in process
memory only: chunks and embeddings are still written to PostgreSQL, so retrieval works, but the
original file cannot be re-read or re-processed later from the store.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import psycopg

from platform_backend.domain.context import PrincipalContext, PrincipalKind, StaffRole
from platform_backend.knowledge.contracts import KnowledgeCode, KnowledgeFailure
from platform_backend.knowledge.embedding import LocalFastEmbed
from platform_backend.knowledge.service import KnowledgeService
from platform_backend.knowledge.storage import PrivateObjectStore, S3PrivateStore
from platform_backend.repositories.postgres import PostgresDatabase

DELETE_ORDER = (
    "embeddings",
    "document_versions",
    "documents",
    "tool_calls",
    "idempotency_operations",
    "agent_steps",
    "audit_logs",
    "escalations",
    "forecast_runs",
    "model_artifacts",
    "message_attachments",
    "agent_runs",
    "messages",
    "conversations",
    "integrations",
    "order_items",
    "orders",
    "inventory",
    "products",
    "customer_identities",
    "customers",
    "object_records",
    "business_memberships",
    "businesses",
)

CSV_TABLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "products",
        (
            "business_id",
            "id",
            "sku",
            "name",
            "unit_price",
            "currency",
            "active",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
    (
        "inventory",
        (
            "business_id",
            "id",
            "product_id",
            "available_qty",
            "reserved_qty",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
    (
        "customers",
        (
            "business_id",
            "id",
            "display_name",
            "contact_reference",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
    (
        "customer_identities",
        (
            "business_id",
            "id",
            "customer_id",
            "channel",
            "external_user_id",
            "link_method",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
    (
        "orders",
        (
            "business_id",
            "id",
            "customer_id",
            "status",
            "currency",
            "delivery_reference",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
    (
        "order_items",
        (
            "business_id",
            "id",
            "order_id",
            "product_id",
            "quantity",
            "reserved_qty",
            "unit_price",
            "created_at",
            "updated_at",
            "version",
        ),
    ),
)

S3_ENV = ("S3_ENDPOINT_URL", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "S3_BUCKET")
DEMO_OWNER_ISSUER = "urn:sme-platform:demo"
DEMO_OWNER_SUBJECT = "sneaker-store-owner"


class InMemoryObjectStore:
    """Process-local object store for a demo import without R2 credentials (same as tests)."""

    bucket = "demo-in-memory"

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, media_type: str) -> str | None:
        self.objects[key] = bytes(data)
        return None

    def read_verified(self, key: str, size: int) -> bytes:
        data = self.objects.get(key)
        if data is None:
            raise KnowledgeFailure(KnowledgeCode.OBJECT_UNAVAILABLE, "Object read unavailable")
        if len(data) != size:
            raise KnowledgeFailure(KnowledgeCode.OBJECT_INTEGRITY, "Object size mismatch")
        return data


def s3_configured() -> bool:
    values = [os.environ.get(name, "") for name in S3_ENV]
    if not all(values):
        return False
    joined = " ".join(values)
    return "CHANGE_ME" not in joined and ".invalid" not in values[0]


def make_object_store(mode: str) -> tuple[PrivateObjectStore, str]:
    if mode == "s3" or (mode == "auto" and s3_configured()):
        store = S3PrivateStore(*(os.environ[name] for name in S3_ENV))
        return store, f"S3/R2 bucket {store.bucket}"
    return InMemoryObjectStore(), "in-memory object store (no R2 credentials; bytes not persisted)"


def ensure_demo_owner(cursor: psycopg.Cursor[tuple[object, ...]]) -> UUID:
    """A local-only owner user so a fresh database can publish RAG documents."""
    cursor.execute(
        "INSERT INTO app_users (id, issuer, subject, display_name, updated_at) "
        "VALUES (%s, %s, %s, %s, now()) "
        "ON CONFLICT (issuer, subject) DO UPDATE SET updated_at = now() RETURNING id",
        (uuid4(), DEMO_OWNER_ISSUER, DEMO_OWNER_SUBJECT, "Demo sneaker store owner"),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Could not create the demo owner user")
    return UUID(str(row[0]))


DOCUMENT_TITLES: dict[str, str] = {
    "care_faq.txt": "Частые вопросы и уход за кроссовками",
    "delivery.txt": "Доставка и самовывоз",
    "payment.txt": "Оплата, рассрочка и акции",
    "return_exchange_policy.txt": "Правила возврата и обмена",
    "size_guide.txt": "Таблица размеров (EU / см)",
}


def detect_business_id(data_dir: Path) -> UUID:
    with (data_dir / "products.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    return UUID(row["business_id"])


def copy_csv(
    cursor: psycopg.Cursor[tuple[object, ...]],
    table: str,
    cols: tuple[str, ...],
    path: Path,
) -> int:
    col_sql = ", ".join(cols)
    query = f"COPY {table} ({col_sql}) FROM STDIN WITH (FORMAT csv, HEADER true)"
    if table == "order_items":
        return copy_deduped_order_items(cursor, query, cols, path)
    with path.open("rb") as handle, cursor.copy(query) as copy:
        while chunk := handle.read(1 << 20):
            copy.write(chunk)
    return cursor.rowcount


def copy_deduped_order_items(
    cursor: psycopg.Cursor[tuple[object, ...]],
    query: str,
    cols: tuple[str, ...],
    path: Path,
) -> int:
    merged: dict[tuple[str, str, str], dict[str, str]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["business_id"], row["order_id"], row["product_id"])
            if key in merged:
                existing = merged[key]
                existing["quantity"] = str(Decimal(existing["quantity"]) + Decimal(row["quantity"]))
                existing["reserved_qty"] = str(
                    Decimal(existing["reserved_qty"]) + Decimal(row["reserved_qty"])
                )
            else:
                merged[key] = row
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=cols)
    writer.writeheader()
    writer.writerows(merged.values())
    with cursor.copy(query) as copy:
        copy.write(buffer.getvalue().encode("utf-8"))
    return cursor.rowcount


def purge_all_businesses(cursor: psycopg.Cursor[tuple[object, ...]]) -> None:
    cursor.execute("UPDATE documents SET published_version_id = NULL")
    for table in DELETE_ORDER:
        cursor.execute(f"DELETE FROM {table}")  # noqa: S608
    cursor.execute(
        "DELETE FROM app_users WHERE issuer LIKE 'https://issuer.example.invalid%' "
        "OR issuer LIKE 'https://issuer.test%' OR issuer LIKE 'http://issuer%'"
    )


def ingest_documents(
    app_database_url: str,
    business_id: UUID,
    owner_user_id: UUID,
    documents_dir: Path,
    store: PrivateObjectStore,
) -> list[tuple[str, int]]:
    database = PostgresDatabase(app_database_url)
    service = KnowledgeService(database, store, LocalFastEmbed())
    principal = PrincipalContext(
        kind=PrincipalKind.USER,
        subject_id=owner_user_id,
        business_id=business_id,
        staff_role=StaffRole.OWNER,
    )
    published: list[tuple[str, int]] = []
    for file_path in sorted(documents_dir.glob("*.txt")):
        title = DOCUMENT_TITLES.get(file_path.name, file_path.stem)
        data = file_path.read_bytes()
        doc_id = service.create_document(principal, title, "CUSTOMER")
        staged = service.stage_version(principal, doc_id, data, "text/plain")
        ready = service.process_version(principal, staged.version_id)
        service.publish(principal, doc_id, staged.version_id, expected_document_version=1)
        published.append((title, ready.chunk_count))
    return published


def main() -> None:
    parser = argparse.ArgumentParser(description="Import sneaker store dataset")
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--business-name", default="Sneaker Shop Almaty")
    parser.add_argument("--timezone", default="Asia/Almaty")
    parser.add_argument("--source-business-id", default="00000000-0000-4000-8000-000000000001")
    parser.add_argument("--documents-only", action="store_true")
    parser.add_argument(
        "--object-store",
        choices=("auto", "s3", "memory"),
        default="auto",
        help="where RAG document bytes go; auto = S3/R2 if real S3_* env is set, else memory",
    )
    parser.add_argument(
        "--no-demo-owner",
        action="store_true",
        help="do not create a local demo OWNER user when no owner can be carried over",
    )
    args = parser.parse_args()
    store, store_label = make_object_store(args.object_store)

    migrator_url = os.environ["MIGRATOR_DATABASE_URL"]
    app_url = os.environ["DATABASE_URL"]
    target_business_id = detect_business_id(args.data_dir)
    source_business_id = UUID(args.source_business_id)

    if args.documents_only:
        with psycopg.connect(migrator_url) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT user_id FROM business_memberships "
                "WHERE business_id = %s AND role = 'OWNER' LIMIT 1",
                (target_business_id,),
            )
            row = cur.fetchone()
            owner_id = row[0] if row is not None else None
        documents_dir = args.data_dir / "documents"
        if owner_id is None or not documents_dir.is_dir():
            raise SystemExit("OWNER membership or documents/ directory not found")
        published = ingest_documents(app_url, target_business_id, owner_id, documents_dir, store)
        print(f"Published {len(published)} RAG documents via {store_label}:")
        for title, chunks in published:
            print(f"  - {title} ({chunks} chunks)")
        return

    with psycopg.connect(migrator_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT channel, provider_account_id, secret_reference, mode, enabled "
                "FROM integrations WHERE business_id = %s",
                (source_business_id,),
            )
            saved_integrations = cur.fetchall()

            cur.execute(
                "SELECT user_id, role FROM business_memberships WHERE business_id = %s",
                (source_business_id,),
            )
            saved_memberships = cur.fetchall()

            if not saved_memberships:
                cur.execute(
                    "SELECT id FROM app_users WHERE issuer NOT LIKE 'https://issuer.%' "
                    "AND issuer NOT LIKE 'http://issuer.%' LIMIT 1"
                )
                fallback = cur.fetchone()
                if fallback is not None:
                    saved_memberships = [(fallback[0], "OWNER")]
            if not saved_memberships and not args.no_demo_owner:
                saved_memberships = [(ensure_demo_owner(cur), "OWNER")]
                print("No existing owner found: created local demo OWNER user")

            purge_all_businesses(cur)

            cur.execute(
                "INSERT INTO businesses (id, name, timezone, configuration_version, updated_at) "
                "VALUES (%s, %s, %s, '1', now())",
                (target_business_id, args.business_name, args.timezone),
            )

            for user_id, role in saved_memberships:
                cur.execute(
                    "INSERT INTO business_memberships "
                    "(business_id, id, user_id, role, updated_at) "
                    "VALUES (%s, %s, %s, %s, now())",
                    (target_business_id, uuid4(), user_id, role),
                )

            for channel, provider_account_id, secret_reference, mode, enabled in saved_integrations:
                cur.execute(
                    "INSERT INTO integrations "
                    "(business_id, id, channel, provider_account_id, secret_reference, "
                    "mode, enabled, updated_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, now())",
                    (
                        target_business_id,
                        uuid4(),
                        channel,
                        provider_account_id,
                        secret_reference,
                        mode,
                        enabled,
                    ),
                )

            counts: dict[str, int] = {}
            for table, cols in CSV_TABLES:
                counts[table] = copy_csv(cur, table, cols, args.data_dir / f"{table}.csv")

        conn.commit()

    print(f"Imported business {target_business_id} ({args.business_name})")
    print(
        f"Transferred {len(saved_memberships)} membership(s), "
        f"{len(saved_integrations)} integration(s)"
    )
    for table, count in counts.items():
        print(f"  {table}: {count}")

    owner_id = next((uid for uid, role in saved_memberships if role == "OWNER"), None)
    documents_dir = args.data_dir / "documents"
    if owner_id is not None and documents_dir.is_dir():
        published = ingest_documents(app_url, target_business_id, owner_id, documents_dir, store)
        print(f"Published {len(published)} RAG documents via {store_label}:")
        for title, chunks in published:
            print(f"  - {title} ({chunks} chunks)")
    else:
        print("Skipped RAG ingestion (no OWNER user or documents/ missing)")


if __name__ == "__main__":
    main()
