"""Check a sneaker store import: row counts in PostgreSQL against the CSV files and stats.json.

Usage (same container and env as the importer):

    python -m platform_backend.demo.check_sneaker_import --data-dir /tmp/sneaker_dataset

Exit code 0 when every table matches, 1 otherwise. Uses MIGRATOR_DATABASE_URL (bypasses RLS).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import psycopg

TABLES = ("products", "inventory", "customers", "customer_identities", "orders", "order_items")
# stats.json key that must equal the CSV row count, where the generator reports one.
STATS_KEYS = {"products": "skus", "customers": "customers", "orders": "orders"}
EXPECTED_DOCUMENTS = 5


def csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def deduped_order_items(path: Path) -> int:
    keys: set[tuple[str, str]] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            keys.add((row["order_id"], row["product_id"]))
    return len(keys)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check sneaker store import row counts")
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--skip-documents", action="store_true")
    args = parser.parse_args()

    stats = json.loads((args.data_dir / "stats.json").read_text(encoding="utf-8"))
    business_id = UUID(stats["business_id"])
    expected: dict[str, int] = {}
    for table in TABLES:
        path = args.data_dir / f"{table}.csv"
        expected[table] = deduped_order_items(path) if table == "order_items" else csv_rows(path)
        if table in STATS_KEYS and expected[table] != stats[STATS_KEYS[table]]:
            print(
                f"CSV {table}.csv has {expected[table]} rows, stats.json says "
                f"{stats[STATS_KEYS[table]]}: regenerate the dataset"
            )
            return 1

    ok = True
    print(f"Business {business_id}")
    print(f"{'table':<22}{'expected':>10}{'in db':>10}")
    with psycopg.connect(os.environ["MIGRATOR_DATABASE_URL"]) as conn, conn.cursor() as cur:
        for table in TABLES:
            cur.execute(f"SELECT count(*) FROM {table} WHERE business_id = %s", (business_id,))  # noqa: S608
            row = cur.fetchone()
            actual = int(row[0]) if row else 0
            mark = "ok" if actual == expected[table] else "MISMATCH"
            ok &= actual == expected[table]
            print(f"{table:<22}{expected[table]:>10}{actual:>10}  {mark}")

        cur.execute(
            "SELECT coalesce(sum(quantity), 0) FROM order_items WHERE business_id = %s",
            (business_id,),
        )
        pairs = int(cur.fetchone()[0])  # type: ignore[index]
        mark = "ok" if pairs == stats["pairs"] else "MISMATCH"
        ok &= pairs == stats["pairs"]
        print(f"{'pairs (sum qty)':<22}{stats['pairs']:>10}{pairs:>10}  {mark}")

        if not args.skip_documents:
            cur.execute(
                "SELECT count(*) FROM documents WHERE business_id = %s "
                "AND published_version_id IS NOT NULL",
                (business_id,),
            )
            docs = int(cur.fetchone()[0])  # type: ignore[index]
            cur.execute("SELECT count(*) FROM embeddings WHERE business_id = %s", (business_id,))
            chunks = int(cur.fetchone()[0])  # type: ignore[index]
            mark = "ok" if docs == EXPECTED_DOCUMENTS and chunks > 0 else "MISMATCH"
            ok &= docs == EXPECTED_DOCUMENTS and chunks > 0
            print(f"{'published documents':<22}{EXPECTED_DOCUMENTS:>10}{docs:>10}  {mark}")
            print(f"{'embedding chunks':<22}{'>0':>10}{chunks:>10}")

    print("IMPORT CHECK PASSED" if ok else "IMPORT CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
