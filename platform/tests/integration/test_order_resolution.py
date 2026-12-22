"""Staff settle an order that needs a person: confirm it, cancel it, write to the customer."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from tests.integration.test_http_reads import http_case  # noqa: F401 - shared fixture

# ruff: noqa: F811 - pytest passes the imported fixture by name

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


def add_order(
    connection,
    tenant,
    *,
    status="NEEDS_ATTENTION",
    quantity="2.0000",
    reserved="0.0000",
    customer=None,
) -> UUID:
    order_id = uuid4()
    connection.execute(
        "INSERT INTO orders(business_id,id,customer_id,status,currency,updated_at) "
        "VALUES (%s,%s,%s,%s,'USD',now())",
        (tenant.business_id, order_id, customer or tenant.customer_id, status),
    )
    connection.execute(
        "INSERT INTO order_items(business_id,id,order_id,product_id,quantity,reserved_qty,"
        "unit_price,updated_at) VALUES (%s,%s,%s,%s,%s,%s,'12.3400',now())",
        (tenant.business_id, uuid4(), order_id, tenant.product_id, quantity, reserved),
    )
    return order_id


def add_customer(connection, tenant, *, channel: str | None = "TELEGRAM") -> UUID:
    customer_id = uuid4()
    connection.execute(
        "INSERT INTO customers(business_id,id,display_name,updated_at) VALUES (%s,%s,'Other',now())",
        (tenant.business_id, customer_id),
    )
    if channel:
        connection.execute(
            "INSERT INTO customer_identities(business_id,id,customer_id,channel,external_user_id,"
            "link_method,updated_at) VALUES (%s,%s,%s,%s,%s,'FIRST_CONTACT',now())",
            (tenant.business_id, uuid4(), customer_id, channel, f"u-{customer_id}"),
        )
    return customer_id


def make_operator(connection, tenant, *, assigned: bool) -> None:
    connection.execute(
        "UPDATE business_memberships SET role='OPERATOR' WHERE business_id=%s AND user_id=%s",
        (tenant.business_id, tenant.user_id),
    )
    if assigned:
        connection.execute(
            "INSERT INTO escalations(business_id,id,run_id,reason_code,assigned_user_id,status,"
            "expected_resume_revision,updated_at) VALUES (%s,%s,%s,'TEST',%s,'CLAIMED',0,now())",
            (tenant.business_id, uuid4(), tenant.run_id, tenant.user_id),
        )


def stock(connection, tenant) -> tuple[Decimal, Decimal]:
    return connection.execute(
        "SELECT available_qty,reserved_qty FROM inventory WHERE business_id=%s AND product_id=%s",
        (tenant.business_id, tenant.product_id),
    ).fetchone()


def audits(connection, tenant, resource_id) -> list[str]:
    rows = connection.execute(
        "SELECT event_type FROM audit_logs WHERE business_id=%s AND resource_id=%s "
        "ORDER BY created_at",
        (tenant.business_id, resource_id),
    ).fetchall()
    return [row[0] for row in rows]


# --- Confirm ------------------------------------------------------------------------------


def test_confirm_reserves_stock_and_confirms(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant)
    response = client.post(f"/orders/{order_id}/confirm", headers=headers, json={"version": 1})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "CONFIRMED" and body["version"] == 2
    assert body["items"][0]["reserved_quantity"] == "2.0000"
    assert body["items"][0]["available_quantity"] == "3.0000"
    assert stock(admin_connection, tenant) == (Decimal(3), Decimal(2))
    assert audits(admin_connection, tenant, order_id) == ["STAFF_ORDER_CONFIRMED"]


def test_confirm_reserves_only_what_is_not_reserved_yet(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    admin_connection.execute(
        "UPDATE inventory SET available_qty=0,reserved_qty=2 WHERE business_id=%s",
        (tenant.business_id,),
    )
    order_id = add_order(admin_connection, tenant, reserved="2.0000")
    response = client.post(f"/orders/{order_id}/confirm", headers=headers, json={"version": 1})
    assert response.status_code == 200
    assert stock(admin_connection, tenant) == (Decimal(0), Decimal(2))


def test_confirm_with_a_shortage_changes_nothing_and_says_so(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant, quantity="6.0000")
    response = client.post(f"/orders/{order_id}/confirm", headers=headers, json={"version": 1})
    assert response.status_code == 409
    assert response.json()["code"] == "INSUFFICIENT_INVENTORY"
    assert stock(admin_connection, tenant) == (Decimal(5), Decimal(0))
    after = client.get(f"/orders/{order_id}", headers=headers).json()
    assert (after["status"], after["version"]) == ("NEEDS_ATTENTION", 1)
    assert audits(admin_connection, tenant, order_id) == ["STAFF_ORDER_CONFIRM_REJECTED"]


def test_confirm_treats_an_unrecorded_stock_as_a_shortage(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant)
    admin_connection.execute("DELETE FROM inventory WHERE business_id=%s", (tenant.business_id,))
    response = client.post(f"/orders/{order_id}/confirm", headers=headers, json={"version": 1})
    assert response.json()["code"] == "INSUFFICIENT_INVENTORY"
    line = client.get(f"/orders/{order_id}", headers=headers).json()["items"][0]
    assert line["available_quantity"] is None


@pytest.mark.parametrize("action", ["confirm", "cancel"])
def test_a_stale_version_changes_nothing(http_case, admin_connection, action):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant)
    admin_connection.execute(
        "UPDATE orders SET version=2 WHERE business_id=%s AND id=%s", (tenant.business_id, order_id)
    )
    response = client.post(f"/orders/{order_id}/{action}", headers=headers, json={"version": 1})
    assert response.status_code == 409 and response.json()["code"] == "STALE_STATE"
    assert stock(admin_connection, tenant) == (Decimal(5), Decimal(0))
    assert audits(admin_connection, tenant, order_id) == []


@pytest.mark.parametrize("action", ["confirm", "cancel"])
@pytest.mark.parametrize("status", ["CONFIRMED", "CANCELLED"])
def test_a_settled_order_cannot_be_settled_again(http_case, admin_connection, action, status):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant, status=status)
    response = client.post(f"/orders/{order_id}/{action}", headers=headers, json={"version": 1})
    assert response.status_code == 409 and response.json()["code"] == "POLICY_REJECTED"


# --- Cancel -------------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["CREATED", "NEEDS_ATTENTION"])
def test_cancel_returns_reserved_stock(http_case, admin_connection, status):
    client, _, tenant, _, _, headers, _ = http_case
    admin_connection.execute(
        "UPDATE inventory SET available_qty=3,reserved_qty=2 WHERE business_id=%s",
        (tenant.business_id,),
    )
    order_id = add_order(admin_connection, tenant, status=status, reserved="2.0000")
    response = client.post(f"/orders/{order_id}/cancel", headers=headers, json={"version": 1})
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert response.json()["items"][0]["reserved_quantity"] == "0.0000"
    assert stock(admin_connection, tenant) == (Decimal(5), Decimal(0))
    assert audits(admin_connection, tenant, order_id) == ["STAFF_ORDER_CANCELLED"]
    listed = client.get("/orders?status=CANCELLED", headers=headers).json()["items"]
    assert [item["id"] for item in listed] == [str(order_id)]


# --- Permissions --------------------------------------------------------------------------


@pytest.mark.parametrize("action", ["confirm", "cancel"])
def test_operator_settles_only_orders_of_assigned_customers(http_case, admin_connection, action):
    client, _, tenant, _, _, headers, _ = http_case
    order_id = add_order(admin_connection, tenant)
    make_operator(admin_connection, tenant, assigned=False)
    path = f"/orders/{order_id}/{action}"
    assert client.post(path, headers=headers, json={"version": 1}).status_code == 404
    make_operator(admin_connection, tenant, assigned=True)
    assert client.post(path, headers=headers, json={"version": 1}).status_code == 200


@pytest.mark.parametrize("action", ["confirm", "cancel"])
def test_another_shops_order_is_not_accessible(http_case, admin_connection, action):
    client, _, _, foreign, _, headers, _ = http_case
    order_id = add_order(admin_connection, foreign)
    path = f"/orders/{order_id}/{action}"
    assert client.post(path, headers=headers, json={"version": 1}).status_code == 404
    assert client.post(path, json={"version": 1}).status_code == 401


# --- The order page -----------------------------------------------------------------------


def test_order_names_its_channel_conversation_and_stock(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    body = client.get(f"/orders/{add_order(admin_connection, tenant)}", headers=headers).json()
    assert body["channel"] == "WEB"
    assert body["channel_connected"] is False
    assert body["conversation_id"] == str(tenant.conversation_id)
    assert body["items"][0]["available_quantity"] == "5.0000"
    other = add_customer(admin_connection, tenant, channel=None)
    body = client.get(
        f"/orders/{add_order(admin_connection, tenant, customer=other)}", headers=headers
    ).json()
    assert (body["channel"], body["channel_connected"], body["conversation_id"]) == (
        None,
        False,
        None,
    )


def test_order_says_when_the_messenger_is_connected(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    customer = add_customer(admin_connection, tenant, channel="TELEGRAM")
    order_id = add_order(admin_connection, tenant, customer=customer)

    class Endpoint:
        class inbox:
            _sender = object()

        class adapter:
            channel = "TELEGRAM"

            @staticmethod
            def build_sender():
                return object()

    client.app.state.channels = {"telegram": Endpoint}
    assert client.get(f"/orders/{order_id}", headers=headers).json()["channel_connected"] is True


# --- Writing to the customer --------------------------------------------------------------


def test_opening_a_chat_creates_one_conversation_and_reuses_it(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    customer = add_customer(admin_connection, tenant)
    path = f"/customers/{customer}/conversation"
    first = client.post(path, headers=headers)
    assert first.status_code == 200
    assert first.json()["created"] is True and first.json()["channel"] == "TELEGRAM"
    again = client.post(path, headers=headers).json()
    assert (again["id"], again["created"]) == (first.json()["id"], False)
    detail = client.get(f"/conversations/{again['id']}", headers=headers).json()
    assert detail["messages"] == [] and detail["channel_connected"] is False
    assert audits(admin_connection, tenant, again["id"]) == ["STAFF_CONVERSATION_OPENED"]


def test_opening_a_chat_keeps_an_escalated_one_and_replaces_a_closed_one(
    http_case, admin_connection
):
    client, _, tenant, _, _, headers, _ = http_case
    path = f"/customers/{tenant.customer_id}/conversation"

    def set_status(value):
        admin_connection.execute(
            "UPDATE conversations SET status=%s WHERE business_id=%s", (value, tenant.business_id)
        )

    set_status("ESCALATED")
    kept = client.post(path, headers=headers).json()
    assert (kept["id"], kept["status"]) == (str(tenant.conversation_id), "ESCALATED")
    set_status("CLOSED")
    replaced = client.post(path, headers=headers).json()
    assert replaced["created"] is True and replaced["id"] != str(tenant.conversation_id)


def test_a_customer_without_a_contact_has_no_chat(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    customer = add_customer(admin_connection, tenant, channel=None)
    response = client.post(f"/customers/{customer}/conversation", headers=headers)
    assert response.status_code == 409 and response.json()["code"] == "POLICY_REJECTED"


def test_opening_a_chat_needs_access_to_the_customer(http_case, admin_connection):
    client, _, tenant, foreign, _, headers, _ = http_case
    assert (
        client.post(f"/customers/{foreign.customer_id}/conversation", headers=headers).status_code
        == 404
    )
    make_operator(admin_connection, tenant, assigned=False)
    path = f"/customers/{tenant.customer_id}/conversation"
    assert client.post(path, headers=headers).status_code == 404
    make_operator(admin_connection, tenant, assigned=True)
    assert client.post(path, headers=headers).status_code == 200


# --- What needs a person ------------------------------------------------------------------


def test_attention_counts_conversations_and_orders(http_case, admin_connection):
    client, _, tenant, foreign, _, headers, _ = http_case
    assert client.get("/attention", headers=headers).json() == {
        "conversations": 0,
        "orders": 0,
        "total": 0,
    }
    add_order(admin_connection, tenant)
    add_order(admin_connection, tenant)
    add_order(admin_connection, foreign)
    admin_connection.execute(
        "UPDATE conversations SET status='ESCALATED' WHERE business_id=%s", (tenant.business_id,)
    )
    assert client.get("/attention", headers=headers).json() == {
        "conversations": 1,
        "orders": 2,
        "total": 3,
    }


def test_operator_counts_and_lists_only_assigned_customers(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case
    mine = add_order(admin_connection, tenant)
    other = add_customer(admin_connection, tenant)
    for _ in range(3):  # newer than the operator's own order
        add_order(admin_connection, tenant, customer=other)
    make_operator(admin_connection, tenant, assigned=False)
    assert client.get("/attention", headers=headers).json()["orders"] == 0
    make_operator(admin_connection, tenant, assigned=True)
    assert client.get("/attention", headers=headers).json()["orders"] == 1
    # Other people's orders never push the operator's own one off the page.
    listed = client.get("/orders?status=NEEDS_ATTENTION&limit=1", headers=headers).json()["items"]
    assert [item["id"] for item in listed] == [str(mine)]


def test_attention_needs_a_signed_in_member(http_case):
    client, _, _, foreign, _, headers, _ = http_case
    assert client.get("/attention").status_code == 401
    assert (
        client.get(
            "/attention", headers={**headers, "X-Business-ID": str(foreign.business_id)}
        ).status_code
        == 403
    )


# --- One list of products with their stock ------------------------------------------------


@pytest.fixture()
def catalog(http_case, admin_connection):
    client, _, tenant, _, _, headers, _ = http_case

    def add(name, available, *, active=True):
        product_id = uuid4()
        admin_connection.execute(
            "INSERT INTO products(business_id,id,sku,name,unit_price,currency,active,updated_at) "
            "VALUES (%s,%s,%s,%s,5,'USD',%s,now())",
            (tenant.business_id, product_id, str(product_id), name, active),
        )
        if available is not None:
            admin_connection.execute(
                "INSERT INTO inventory(business_id,id,product_id,available_qty,reserved_qty,"
                "updated_at) VALUES (%s,%s,%s,%s,1,now())",
                (tenant.business_id, uuid4(), product_id, available),
            )

    add("Boot black 42", 0)
    add("Boot white 42", 2)
    add("Cap unrecorded", None)
    add("Retired boot", 0, active=False)

    def read(query=""):
        response = client.get(f"/catalog{query}", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    return read


def test_catalog_lists_every_product_with_price_and_stock_without_a_search(catalog):
    body = catalog()
    assert [item["name"] for item in body["items"]] == [
        "Boot black 42",
        "Boot white 42",
        "Cap unrecorded",
        "Retired boot",
        "Synthetic product",
    ]
    assert body["counts"] == {"all": 5, "low": 1, "out": 1}
    assert body["low_stock_max"] == 2
    white, cap = body["items"][1], body["items"][2]
    assert (white["unit_price"], white["available_quantity"], white["reserved_quantity"]) == (
        "5.0000",
        "2.0000",
        "1.0000",
    )
    assert white["observed_at"]
    assert (cap["available_quantity"], cap["reserved_quantity"], cap["observed_at"]) == (
        None,
        None,
        None,
    )


def test_catalog_filters_what_ran_out_and_what_is_running_low(catalog):
    # Products taken off sale are not something to restock.
    assert [item["name"] for item in catalog("?stock=out")["items"]] == ["Boot black 42"]
    assert [item["name"] for item in catalog("?stock=low")["items"]] == ["Boot white 42"]


def test_catalog_search_counts_and_pages(catalog):
    found = catalog("?q=42 boot")
    assert [item["name"] for item in found["items"]] == ["Boot black 42", "Boot white 42"]
    assert found["counts"] == {"all": 2, "low": 1, "out": 1}
    assert [item["name"] for item in catalog("?limit=1&offset=1")["items"]] == ["Boot white 42"]


def test_catalog_shows_one_product_by_id(http_case):
    client, _, tenant, foreign, _, headers, _ = http_case
    mine = client.get(f"/catalog?product_id={tenant.product_id}", headers=headers).json()
    assert [item["id"] for item in mine["items"]] == [str(tenant.product_id)]
    other = client.get(f"/catalog?product_id={foreign.product_id}", headers=headers).json()
    assert other["items"] == []


def test_catalog_needs_a_member_and_valid_filters(http_case):
    client, _, _, foreign, _, headers, _ = http_case
    assert client.get("/catalog").status_code == 401
    assert client.get("/catalog?stock=weird", headers=headers).status_code == 422
    assert (
        client.get(
            "/catalog", headers={**headers, "X-Business-ID": str(foreign.business_id)}
        ).status_code
        == 403
    )
