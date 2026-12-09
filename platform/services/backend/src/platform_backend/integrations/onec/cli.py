"""Command line for 1C imports. Uses DATABASE_URL (the runtime role, so RLS applies) and
acts as an owner of the business, checked against business_memberships like the API.

    python -m platform_backend.integrations.onec.cli import-file \\
        --business-id <uuid> --owner-user-id <uuid> 1c_exchange/import0_1.zip
    python -m platform_backend.integrations.onec.cli import-odata \\
        --business-id <uuid> --owner-user-id <uuid> \\
        --url https://1c.example.kz/trade --username exchange \\
        --secret-reference env:ONEC_SHOP_PASSWORD [--save]
    python -m platform_backend.integrations.onec.cli export-orders ... --out orders.xml
    python -m platform_backend.integrations.onec.cli runs ...

The password is only ever read from the environment variable named by
``--secret-reference``; there is deliberately no ``--password`` flag.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

from platform_backend.domain.context import PrincipalContext, PrincipalKind, StaffRole
from platform_backend.domain.errors import DomainFailure
from platform_backend.integrations.onec.commerceml import read_paths
from platform_backend.integrations.onec.config import ConnectionSettings
from platform_backend.integrations.onec.sources import odata_loader
from platform_backend.integrations.onec.sync import OneCSyncService
from platform_backend.repositories.postgres import PostgresDatabase


def _principal(args: argparse.Namespace) -> PrincipalContext:
    return PrincipalContext(
        kind=PrincipalKind.USER,
        subject_id=args.owner_user_id,
        business_id=args.business_id,
        staff_role=StaffRole.OWNER,
    )


def _print_run(row: dict[str, Any]) -> None:
    print(f"run {row['id']}: {row['status']} ({row['transport']})")
    if row.get("error_code"):
        print(f"  error {row['error_code']}: {row['error_message']}")
    for entity, counts in (row.get("counts") or {}).items():
        print(f"  {entity}: {json.dumps(counts, ensure_ascii=False)}")
    for warning in (row.get("warnings") or [])[:20]:
        print(f"  ! {warning}")


def _settings(args: argparse.Namespace, service: OneCSyncService) -> ConnectionSettings:
    stored = service.get_connection(_principal(args))
    base = stored[0] if stored else ConnectionSettings()
    updates: dict[str, Any] = {}
    for option in ("price_type", "default_currency", "base_url", "username", "secret_reference"):
        value = getattr(args, option.replace("base_url", "url"), None)
        if value is not None:
            updates[option] = value
    if getattr(args, "warehouse", None):
        updates["warehouses"] = args.warehouse
    if getattr(args, "since_days", None):
        updates["documents_since_days"] = args.since_days
    if getattr(args, "no_documents", False):
        updates["import_documents"] = False
    return ConnectionSettings.model_validate({**base.model_dump(), **updates})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="onec", description="1C integration")
    commands = parser.add_subparsers(dest="command", required=True)

    def common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--business-id", type=UUID, required=True)
        sub.add_argument("--owner-user-id", type=UUID, required=True)

    def mapping(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--price-type", help="price type name or id, e.g. Розничная")
        sub.add_argument("--warehouse", action="append", help="warehouse name or id (repeat)")
        sub.add_argument("--default-currency")
        sub.add_argument("--no-documents", action="store_true", help="skip orders/sales")

    file_cmd = commands.add_parser("import-file", help="import CommerceML files or a zip")
    common(file_cmd)
    mapping(file_cmd)
    file_cmd.add_argument("paths", nargs="+", type=Path)

    odata_cmd = commands.add_parser("import-odata", help="import from the 1C OData interface")
    common(odata_cmd)
    mapping(odata_cmd)
    odata_cmd.add_argument("--url", help="infobase publication URL, without /odata/...")
    odata_cmd.add_argument("--username")
    odata_cmd.add_argument("--secret-reference", help="env:ONEC_<NAME> holding the password")
    odata_cmd.add_argument("--since-days", type=int, help="sales documents window")
    odata_cmd.add_argument("--save", action="store_true", help="store these settings")

    export_cmd = commands.add_parser("export-orders", help="confirmed orders as CommerceML")
    common(export_cmd)
    export_cmd.add_argument("--out", type=Path, required=True)
    export_cmd.add_argument("--dry-run", action="store_true", help="do not mark as exported")

    runs_cmd = commands.add_parser("runs", help="recent sync runs")
    common(runs_cmd)
    runs_cmd.add_argument("--limit", type=int, default=10)

    args = parser.parse_args(argv)
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    service = OneCSyncService(PostgresDatabase(database_url))
    principal = _principal(args)
    try:
        if args.command == "import-file":
            settings = _settings(args, service)
            paths = list(args.paths)
            row = service.import_snapshot(
                principal, "COMMERCEML", lambda: read_paths(paths), settings.mapping_options()
            )
            _print_run(row)
            return 0 if row["status"] in {"SUCCEEDED", "PARTIAL"} else 1
        if args.command == "import-odata":
            settings = _settings(args, service).model_copy(update={"transport": "ODATA"})
            if args.save:
                stored = service.get_connection(principal)
                service.save_connection(principal, settings, stored[1] if stored else None)
            row = service.import_snapshot(
                principal, "ODATA", odata_loader(settings), settings.mapping_options()
            )
            _print_run(row)
            return 0 if row["status"] in {"SUCCEEDED", "PARTIAL"} else 1
        if args.command == "export-orders":
            data, count = service.export_orders(principal, mark_exported=not args.dry_run)
            args.out.write_bytes(data)
            print(f"exported {count} order(s) to {args.out}")
            return 0
        for row in service.list_runs(principal, args.limit):
            _print_run(row)
        return 0
    except DomainFailure as exc:
        print(f"{exc.code.value}: {exc.safe_message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
