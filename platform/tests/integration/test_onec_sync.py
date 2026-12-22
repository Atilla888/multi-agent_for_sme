"""1C sync against real PostgreSQL: runtime role, forced RLS, owner-only, idempotent."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest

from platform_backend.application.orders import OrderService
from platform_backend.application.queries import QueryService
from platform_backend.domain.context import PrincipalContext, PrincipalKind, StaffRole
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.domain.models import OrderLineRequest
from platform_backend.integrations.onec.commerceml import read_package
from platform_backend.integrations.onec.config import ConnectionSettings
from platform_backend.integrations.onec.mapping import MappingOptions
from platform_backend.integrations.onec.sources import commerceml_loader, odata_loader
from platform_backend.integrations.onec.sync import OneCSyncService
from platform_backend.repositories.postgres import PostgresDatabase
from tests.onec_support import (
    COMMERCEML,
    ODATA_BASE,
    ODATA_PASSWORD,
    ODATA_USER,
    ODataMock,
    package_files,
    package_zip,
)
from tests.support import seed_tenant

pytestmark = [pytest.mark.postgres, pytest.mark.integration]

NIKE_42 = "c0ffee00-0000-4000-8000-000000000001#f00d0000-0000-4000-8000-000000000042"
NOVEMBER = (datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC))


@pytest.fixture()
def case(admin_connection, runtime_url):
    tenant = seed_tenant(admin_connection)
    admin_connection.execute(
        "UPDATE businesses SET timezone='Asia/Almaty' WHERE id=%s", (tenant.business_id,)
    )
    database = PostgresDatabase(runtime_url)
    owner = PrincipalContext(
        PrincipalKind.USER, tenant.user_id, tenant.business_id, staff_role=StaffRole.OWNER
    )
    return tenant, database, OneCSyncService(database, batch_size=3), owner


def _count(admin, table: str, business_id) -> int:
    row = admin.execute(
        f"SELECT count(*) FROM {table} WHERE business_id=%s",  # noqa: S608
        (business_id,),
    ).fetchone()
    return int(row[0])


def _snapshot_counts(admin, business_id) -> dict[str, int]:
    tables = ("products", "inventory", "customers", "orders", "order_items", "external_refs")
    return {table: _count(admin, table, business_id) for table in tables}


def _import(service, owner, files, options: MappingOptions | None = None):
    load = commerceml_loader(files)
    return service.import_snapshot(owner, "COMMERCEML", load, options or MappingOptions())


def test_commerceml_package_fills_platform_tables(case, admin_connection) -> None:
    tenant, _, service, owner = case
    before = _snapshot_counts(admin_connection, tenant.business_id)

    run = _import(service, owner, [("import0_1.zip", package_zip())])

    assert run["status"] == "PARTIAL"  # one Товар without Ид and one return were skipped
    assert run["counts"]["products"]["created"] == 7
    assert run["counts"]["inventory"]["created"] == 5  # shoelaces have no offer yet
    assert run["counts"]["customers"]["created"] == 3
    assert run["counts"]["orders"]["created"] == 3
    assert run["counts"]["skipped_source_records"] == 2
    after = _snapshot_counts(admin_connection, tenant.business_id)
    assert after["products"] - before["products"] == 7
    assert after["orders"] - before["orders"] == 3

    product = admin_connection.execute(
        "SELECT p.sku,p.name,p.unit_price,p.currency,p.active,i.available_qty "
        "FROM external_refs r JOIN products p ON p.business_id=r.business_id AND p.id=r.entity_id "
        "JOIN inventory i ON i.business_id=p.business_id AND i.product_id=p.id "
        "WHERE r.business_id=%s AND r.entity_type='PRODUCT' AND r.external_id=%s",
        (tenant.business_id, NIKE_42),
    ).fetchone()
    assert product == (
        "AM90-42-белый",
        "Кроссовки Nike Air Max 90 (42, белый)",
        Decimal("45990.0000"),
        "KZT",
        True,
        Decimal("7.0000"),
    )
    laces = admin_connection.execute(
        "SELECT unit_price,active FROM products WHERE business_id=%s AND sku='LACE-120'",
        (tenant.business_id,),
    ).fetchone()
    assert laces == (Decimal("0.0000"), False)  # no price in 1C yet: hidden from agents

    order = admin_connection.execute(
        "SELECT o.status,o.created_at = ('2026-11-03 14:22:10'::timestamp AT TIME ZONE "
        "'Asia/Almaty'),c.display_name,c.contact_reference "
        "FROM external_refs r JOIN orders o ON o.business_id=r.business_id AND o.id=r.entity_id "
        "JOIN customers c ON c.business_id=o.business_id AND c.id=o.customer_id "
        "WHERE r.business_id=%s AND r.entity_type='ORDER' AND r.external_id=%s",
        (tenant.business_id, "0bde0000-0000-4000-8000-000000000001"),
    ).fetchone()
    assert order == ("CONFIRMED", True, "Асхат Нурланов", "+7 701 555 12 34")


def test_sales_report_works_on_imported_data(case) -> None:
    _, database, service, owner = case
    _import(service, owner, package_files())

    report = QueryService(database).report(owner, *NOVEMBER, "MONTH", "CONFIRMED_ORDER_VALUE", None)
    kzt = [point for point in report["series"] if point["currency"] == "KZT"]
    # УТ-000123: 45 990 + 2 × 2 500; ЧК-000981: 2 × 45 990 + 4 510; the cancelled order is out.
    assert [Decimal(point["value"]) for point in kzt] == [Decimal("147480")]
    units = QueryService(database).report(owner, *NOVEMBER, "DAY", "CONFIRMED_ORDER_UNITS", None)
    days = {point["period"][:10]: Decimal(point["value"]) for point in units["series"]}
    assert days == {"2026-11-03": Decimal(3), "2026-11-15": Decimal(3)}


def test_rerun_is_idempotent(case, admin_connection) -> None:
    tenant, _, service, owner = case
    _import(service, owner, package_files())
    versions = admin_connection.execute(
        "SELECT sum(version) FROM products WHERE business_id=%s", (tenant.business_id,)
    ).fetchone()
    before = _snapshot_counts(admin_connection, tenant.business_id)

    run = _import(service, owner, [("package.zip", package_zip())])

    assert _snapshot_counts(admin_connection, tenant.business_id) == before
    for entity in ("products", "inventory", "customers", "orders"):
        counts = run["counts"][entity]
        assert counts["created"] == counts["updated"] == 0, entity
    assert run["counts"]["products"]["unchanged"] == 7
    assert (
        admin_connection.execute(
            "SELECT sum(version) FROM products WHERE business_id=%s", (tenant.business_id,)
        ).fetchone()
        == versions
    )


def test_changed_records_update_with_version_checks(case, admin_connection) -> None:
    tenant, _, service, owner = case
    _import(service, owner, package_files())
    product_id = admin_connection.execute(
        "SELECT entity_id FROM external_refs WHERE business_id=%s AND external_id=%s "
        "AND entity_type='PRODUCT'",
        (tenant.business_id, NIKE_42),
    ).fetchone()[0]
    # A staff member renames the product and the platform reserves 2 pairs meanwhile.
    admin_connection.execute(
        "UPDATE products SET name='Nike 42 (витрина)',version=version+1 "
        "WHERE business_id=%s AND id=%s",
        (tenant.business_id, product_id),
    )
    admin_connection.execute(
        "UPDATE inventory SET available_qty=5,reserved_qty=2,version=version+1 "
        "WHERE business_id=%s AND product_id=%s",
        (tenant.business_id, product_id),
    )

    changes = (COMMERCEML / "offers_changes.xml").read_bytes()
    run = _import(service, owner, [("offers_changes.xml", changes)])

    assert run["status"] == "SUCCEEDED"
    assert run["counts"]["products"] == {
        "created": 0,
        "updated": 1,
        "unchanged": 0,
        "skipped": 0,
        "local_edits_overwritten": 1,
    }
    row = admin_connection.execute(
        "SELECT p.name,p.unit_price,p.version,i.available_qty,i.reserved_qty "
        "FROM products p JOIN inventory i ON i.business_id=p.business_id AND i.product_id=p.id "
        "WHERE p.business_id=%s AND p.id=%s",
        (tenant.business_id, product_id),
    ).fetchone()
    # 1C is the master for the name and price; the 5 pairs in 1C minus 2 reserved are free.
    assert row == (
        "Кроссовки Nike Air Max 90 (42, белый)",
        Decimal("47990.0000"),
        3,
        Decimal("3.0000"),
        Decimal("2.0000"),
    )
    other = admin_connection.execute(
        "SELECT count(*) FROM products WHERE business_id=%s AND version>1 AND id<>%s",
        (tenant.business_id, product_id),
    ).fetchone()[0]
    assert other == 0  # a change-only package touches nothing else


def test_changed_document_replaces_lines_and_status(case, admin_connection) -> None:
    tenant, _, service, owner = case
    _import(service, owner, package_files())
    edited = (
        (COMMERCEML / "orders.xml")
        .read_text("utf-8")
        .replace(
            "<Количество>2</Количество>\n        <Сумма>5000.00</Сумма>",
            "<Количество>3</Количество>\n        <Сумма>7500.00</Сумма>",
        )
        .replace(
            "<Наименование>Отменен</Наименование>\n        <Значение>false</Значение>",
            "<Наименование>Отменен</Наименование>\n        <Значение>true</Значение>",
        )
    )
    run = _import(service, owner, [("orders.xml", edited.encode())])
    assert run["counts"]["orders"]["updated"] == 1
    assert run["counts"]["orders"]["unchanged"] == 2
    row = admin_connection.execute(
        "SELECT o.status,o.version,sum(i.quantity) FROM external_refs r "
        "JOIN orders o ON o.business_id=r.business_id AND o.id=r.entity_id "
        "JOIN order_items i ON i.business_id=o.business_id AND i.order_id=o.id "
        "WHERE r.business_id=%s AND r.external_id=%s GROUP BY o.status,o.version",
        (tenant.business_id, "0bde0000-0000-4000-8000-000000000001"),
    ).fetchone()
    assert row == ("NEEDS_ATTENTION", 2, Decimal("4.0000"))


def test_malformed_package_fails_and_writes_nothing(case, admin_connection) -> None:
    tenant, _, service, owner = case
    before = _snapshot_counts(admin_connection, tenant.business_id)
    broken = (COMMERCEML / "offers0_1.xml").read_bytes()[:-200]

    run = _import(service, owner, [*package_files()[:1], ("offers0_1.xml", broken)])

    assert run["status"] == "FAILED"
    assert run["error_code"] == "INVALID_SOURCE"
    assert "offers0_1.xml: malformed XML" in run["error_message"]
    assert _snapshot_counts(admin_connection, tenant.business_id) == before
    assert service.list_runs(owner, 5)[0]["id"] == run["id"]
    audit = admin_connection.execute(
        "SELECT detail->>'status' FROM audit_logs WHERE business_id=%s "
        "AND event_type='ONEC_SYNC_FINISHED' AND resource_id=%s",
        (tenant.business_id, run["id"]),
    ).fetchone()
    assert audit == ("FAILED",)


def test_odata_sync_from_mocked_base(case, admin_connection, monkeypatch) -> None:
    tenant, database, service, owner = case
    monkeypatch.setenv("ONEC_TEST_PASSWORD", ODATA_PASSWORD)
    monkeypatch.setattr(
        "socket.getaddrinfo", lambda *_a, **_k: [(2, 1, 6, "", ("93.184.216.34", 0))]
    )
    settings = ConnectionSettings(
        transport="ODATA",
        base_url=ODATA_BASE,
        username=ODATA_USER,
        secret_reference="env:ONEC_TEST_PASSWORD",
        documents_since_days=3650,
    )
    mock = ODataMock()
    load = odata_loader(settings, transport=mock.transport())

    run = service.import_snapshot(owner, "ODATA", load, settings.mapping_options())

    assert run["status"] == "SUCCEEDED", run
    assert run["counts"]["orders"]["created"] == 4
    assert run["counts"]["customers"]["created"] == 2
    statuses = dict(
        admin_connection.execute(
            "SELECT r.metadata->>'number',o.status FROM external_refs r JOIN orders o "
            "ON o.business_id=r.business_id AND o.id=r.entity_id "
            "WHERE r.business_id=%s AND r.entity_type='ORDER'",
            (tenant.business_id,),
        ).fetchall()
    )
    assert statuses == {
        "ДП00-000045": "CONFIRMED",
        "ДП00-000046": "CONFIRMED",
        "ДП00-000047": "NEEDS_ATTENTION",
        "ЗК00-000012": "CREATED",
    }
    report = QueryService(database).report(owner, *NOVEMBER, "MONTH", "CONFIRMED_ORDER_VALUE", None)
    assert [Decimal(p["value"]) for p in report["series"]] == [Decimal("228971")]

    again = service.import_snapshot(
        owner,
        "ODATA",
        odata_loader(settings, transport=ODataMock().transport()),
        settings.mapping_options(),
    )
    assert again["status"] == "SUCCEEDED"
    assert all(
        again["counts"][entity]["created"] == again["counts"][entity]["updated"] == 0
        for entity in ("products", "inventory", "customers", "orders")
    )
    authorization = mock.requests[0].headers["authorization"]
    assert ODATA_PASSWORD not in str(run) and authorization.startswith("Basic ")


def test_odata_with_wrong_secret_records_a_safe_failure(case, monkeypatch) -> None:
    _, _, service, owner = case
    monkeypatch.setenv("ONEC_TEST_PASSWORD", "not-the-password")
    monkeypatch.setenv("ONEC_ALLOW_PRIVATE_NETWORK", "true")
    settings = ConnectionSettings(
        transport="ODATA",
        base_url=ODATA_BASE,
        username=ODATA_USER,
        secret_reference="env:ONEC_TEST_PASSWORD",
    )
    run = service.import_snapshot(
        owner,
        "ODATA",
        odata_loader(settings, transport=ODataMock().transport()),
        settings.mapping_options(),
    )
    assert run["status"] == "FAILED"
    assert "credentials" in run["error_message"]
    assert "not-the-password" not in str(run)


def test_only_owner_of_this_business_can_sync(case, admin_connection, runtime_url) -> None:
    tenant, database, service, owner = case
    operator = seed_tenant(admin_connection, role="OPERATOR")
    as_operator = PrincipalContext(
        PrincipalKind.USER, operator.user_id, operator.business_id, staff_role=StaffRole.OPERATOR
    )
    with pytest.raises(DomainFailure) as failure:
        _import(service, as_operator, package_files())
    assert failure.value.code is ErrorCode.FORBIDDEN
    stranger = PrincipalContext(
        PrincipalKind.USER, operator.user_id, tenant.business_id, staff_role=StaffRole.OWNER
    )
    with pytest.raises(DomainFailure):
        service.list_runs(stranger, 5)

    _import(service, owner, package_files())
    with psycopg.connect(runtime_url) as connection:
        connection.execute(
            "SELECT set_config('app.current_business_id', %s, false)",
            (str(operator.business_id),),
        )
        leaked = connection.execute(
            "SELECT count(*) FROM external_refs WHERE business_id=%s", (tenant.business_id,)
        ).fetchone()[0]
    assert leaked == 0  # forced RLS on the new table


def test_second_concurrent_run_is_rejected(case) -> None:
    _, _, service, owner = case
    first = service.start_run(owner, "COMMERCEML")
    with pytest.raises(DomainFailure) as failure:
        service.start_run(owner, "ODATA")
    assert failure.value.code is ErrorCode.CONFLICT
    finished = service.execute(owner, first, commerceml_loader(package_files()), MappingOptions())
    assert finished["status"] == "PARTIAL"
    service.start_run(owner, "COMMERCEML")  # free again


def test_connection_settings_are_version_checked(case) -> None:
    _, _, service, owner = case
    settings = ConnectionSettings(
        transport="ODATA",
        base_url=ODATA_BASE,
        username=ODATA_USER,
        secret_reference="env:ONEC_SHOP_PASSWORD",
        price_type="Розничная",
        warehouses=["Магазин Достык Плаза"],
    )
    assert service.save_connection(owner, settings, None) == 1
    stored, version = service.get_connection(owner)
    assert stored == settings and version == 1
    assert service.save_connection(owner, settings, 1) == 2
    with pytest.raises(DomainFailure) as failure:
        service.save_connection(owner, settings, 1)
    assert failure.value.code is ErrorCode.STALE_STATE


def test_confirmed_platform_orders_export_and_status_comes_back(case, admin_connection) -> None:
    tenant, database, service, owner = case
    _import(service, owner, package_files())
    orders = OrderService(database)
    created = orders.create_order(
        tenant.context(operation_key="onec-export"),
        tenant.customer_id,
        (OrderLineRequest(tenant.product_id, "2.0000", 1),),
    )
    orders.reserve_inventory(
        tenant.context(operation_key="onec-export-reserve"),
        UUID(created["order_id"]),
        1,
        {tenant.product_id: 1},
    )

    data, count = service.export_orders(owner)
    assert count == 1  # imported 1C orders are never sent back
    exported = read_package([("orders.xml", data)])
    document = exported.documents[created["order_id"]]
    assert document.lines[0].quantity == Decimal(2)
    assert service.export_orders(owner)[1] == 0  # already exported, unchanged

    # 1C cancels the order and sends its status back in the next exchange.
    cancelled = data.decode().replace(
        "<Значение>Подтвержден</Значение>",
        "<Значение>Отменен</Значение></ЗначениеРеквизита><ЗначениеРеквизита>"
        "<Наименование>Отменен</Наименование><Значение>true</Значение>",
    )
    run = _import(service, owner, [("orders.xml", cancelled.encode())])
    assert run["counts"]["orders"]["updated"] == 1
    status, reserved = admin_connection.execute(
        "SELECT o.status,sum(i.reserved_qty) FROM orders o JOIN order_items i "
        "ON i.business_id=o.business_id AND i.order_id=o.id WHERE o.business_id=%s AND o.id=%s "
        "GROUP BY o.status",
        (tenant.business_id, created["order_id"]),
    ).fetchone()
    assert (status, reserved) == ("NEEDS_ATTENTION", Decimal("2.0000"))  # lines untouched

    # Staff then cancel it here. The next exchange must not bring the case back.
    admin_connection.execute(
        "UPDATE orders SET status='CANCELLED',version=version+1 WHERE business_id=%s AND id=%s",
        (tenant.business_id, created["order_id"]),
    )
    _import(service, owner, [("orders.xml", cancelled.encode())])
    assert admin_connection.execute(
        "SELECT status FROM orders WHERE business_id=%s AND id=%s",
        (tenant.business_id, created["order_id"]),
    ).fetchone() == ("CANCELLED",)
    product = admin_connection.execute(
        "SELECT name,active FROM products WHERE business_id=%s AND id=%s",
        (tenant.business_id, tenant.product_id),
    ).fetchone()
    assert product == ("Synthetic product", True)  # the echoed line did not rewrite it
    assert _count(admin_connection, "customers", tenant.business_id) == 4  # no duplicate


def test_cli_imports_files_and_lists_runs(case, runtime_url, tmp_path, monkeypatch, capsys) -> None:
    from platform_backend.integrations.onec import cli

    tenant, _, _, _ = case
    monkeypatch.setenv("DATABASE_URL", runtime_url)
    package = tmp_path / "import0_1.zip"
    package.write_bytes(package_zip())
    scope = ["--business-id", str(tenant.business_id), "--owner-user-id", str(tenant.user_id)]

    assert cli.main(["import-file", *scope, "--price-type", "Розничная", str(package)]) == 0
    output = capsys.readouterr().out
    assert "PARTIAL (COMMERCEML)" in output and '"created": 7' in output

    out = tmp_path / "orders.xml"
    assert cli.main(["export-orders", *scope, "--out", str(out), "--dry-run"]) == 0
    assert out.read_bytes().startswith(b"<?xml")
    assert cli.main(["runs", *scope]) == 0
    assert (
        cli.main(
            [
                "import-file",
                "--business-id",
                str(tenant.business_id),
                "--owner-user-id",
                str(tenant.customer_id),
                str(package),
            ]
        )
        == 1
    )
    assert "FORBIDDEN" in capsys.readouterr().err
