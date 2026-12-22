"""Staff profile name: GET and PATCH /me, and the two database functions behind them."""

from uuid import uuid4

import psycopg
import pytest

from platform_backend.repositories.postgres import PostgresDatabase
from tests.integration.test_http_reads import http_case  # noqa: F401  (shared fixture)
from tests.security.test_identity import token
from tests.support import seed_tenant

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


def _stored(connection, user_id):
    return connection.execute(
        "SELECT display_name, version FROM app_users WHERE id=%s", (user_id,)
    ).fetchone()


def test_name_is_empty_until_it_is_set_then_kept_and_audited(http_case, admin_connection):  # noqa: F811
    client, _, tenant, _, _, headers, _ = http_case
    assert client.get("/me", headers=headers).json()["display_name"] is None
    saved = client.patch("/me", headers=headers, json={"display_name": "  Аружан   Касым "})
    assert saved.status_code == 200
    assert saved.json() == {"display_name": "Аружан Касым"}
    assert client.get("/me", headers=headers).json()["display_name"] == "Аружан Касым"
    assert _stored(admin_connection, tenant.user_id) == ("Аружан Касым", 2)
    audit = admin_connection.execute(
        "SELECT actor_scope, resource_id, detail FROM audit_logs "
        "WHERE business_id=%s AND event_type='STAFF_PROFILE_RENAMED'",
        (tenant.business_id,),
    ).fetchall()
    # The name itself is personal data, so the audit row does not repeat it.
    assert audit == [(f"USER:{tenant.user_id}", tenant.user_id, {})]


@pytest.mark.parametrize(
    "body",
    [
        {"display_name": ""},
        {"display_name": "   "},
        {"display_name": "x" * 81},
        {"display_name": "a\x00b"},
        {"display_name": None},
        {},
    ],
)
def test_invalid_names_are_refused_and_nothing_is_saved(http_case, admin_connection, body):  # noqa: F811
    client, _, tenant, _, _, headers, _ = http_case
    assert client.patch("/me", headers=headers, json=body).status_code == 422
    assert _stored(admin_connection, tenant.user_id) == (None, 1)


def test_the_longest_name_counts_characters_not_bytes(http_case):  # noqa: F811
    client, _, _, _, _, headers, _ = http_case
    name = "Ә" * 80
    saved = client.patch("/me", headers=headers, json={"display_name": name})
    assert saved.json() == {"display_name": name}


def test_operator_changes_only_their_own_name(http_case, admin_connection):  # noqa: F811
    client, _, tenant, foreign, private, headers, _ = http_case
    operator = uuid4()
    admin_connection.execute(
        "INSERT INTO app_users(id,issuer,subject,updated_at) VALUES (%s,%s,%s,now())",
        (operator, "https://issuer.example.invalid", str(operator)),
    )
    admin_connection.execute(
        "INSERT INTO business_memberships(business_id,id,user_id,role,updated_at) "
        "VALUES (%s,%s,%s,'OPERATOR',now())",
        (tenant.business_id, uuid4(), operator),
    )
    sent = {**headers, "Authorization": f"Bearer {token(private, operator)}"}
    # Naming someone else in the body is refused, not ignored.
    pointed = client.patch(
        "/me", headers=sent, json={"display_name": "Чужое", "subject": str(tenant.user_id)}
    )
    assert pointed.status_code == 422
    assert client.patch("/me", headers=sent, json={"display_name": "Дана"}).status_code == 200
    assert _stored(admin_connection, operator)[0] == "Дана"
    assert _stored(admin_connection, tenant.user_id) == (None, 1)
    assert _stored(admin_connection, foreign.user_id) == (None, 1)


@pytest.mark.parametrize("case", ["missing", "foreign-business", "platform-admin"])
def test_rename_needs_a_membership_in_the_selected_business(http_case, admin_connection, case):  # noqa: F811
    client, _, tenant, foreign, private, headers, _ = http_case
    sent = {**headers, "X-Business-ID": str(foreign.business_id)}
    if case == "missing":
        sent.pop("Authorization")
    if case == "platform-admin":
        admin = token(private, tenant.user_id, realm_access={"roles": ["platform_admin"]})
        sent["Authorization"] = f"Bearer {admin}"
        assert client.get("/me", headers=sent).json()["display_name"] is None
    response = client.patch("/me", headers=sent, json={"display_name": "Mallory"})
    assert response.status_code == (401 if case == "missing" else 403)
    assert _stored(admin_connection, tenant.user_id) == (None, 1)


def test_database_functions_stop_at_the_current_business(admin_connection, runtime_url):
    tenant, foreign = seed_tenant(admin_connection), seed_tenant(admin_connection)
    admin_connection.execute(
        "UPDATE app_users SET display_name='Foreign owner' WHERE id=%s", (foreign.user_id,)
    )
    with PostgresDatabase(runtime_url).transaction(tenant.business_id) as repository:
        assert repository.get_staff_display_name(foreign.user_id) is None
        assert (
            repository.set_staff_display_name(foreign.user_id, "Taken", "USER:test", uuid4())
            is None
        )
    assert _stored(admin_connection, foreign.user_id) == ("Foreign owner", 1)
    with psycopg.connect(runtime_url, autocommit=True) as connection:
        # Without a selected business there is nobody to find, and the table itself stays closed.
        assert connection.execute(
            "SELECT get_staff_display_name(%s)", (foreign.user_id,)
        ).fetchone() == (None,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("UPDATE app_users SET display_name='x'")
