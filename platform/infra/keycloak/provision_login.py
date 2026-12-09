"""Local-dev Keycloak realm + tenant bootstrap for the staff dashboard.

Not for production or shared environments. Uses stdlib only so it can run from
the host Python interpreter against a locally exposed Keycloak on 127.0.0.1.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

KC_URL = os.environ.get("KC_URL", "http://127.0.0.1:8080")
ADMIN_USER = os.environ["KEYCLOAK_ADMIN"]
ADMIN_PASSWORD = os.environ["KEYCLOAK_ADMIN_PASSWORD"]
REALM = os.environ.get("REALM", "sme")
CLIENT_ID = os.environ.get("CLIENT_ID", "staff-dashboard")
APP_ORIGIN = os.environ.get("APP_ORIGIN", "http://127.0.0.1:3001")
AUDIENCE = os.environ.get("AUDIENCE", "business-api")
STAFF_USERNAME = os.environ.get("STAFF_USERNAME", "owner")
STAFF_PASSWORD = os.environ.get("STAFF_PASSWORD", "owner123")
STAFF_EMAIL = os.environ.get("STAFF_EMAIL", "owner@example.local")
BUSINESS_ID = os.environ.get("BUSINESS_ID", "00000000-0000-4000-8000-000000000001")
POSTGRES_CONTAINER = os.environ.get("POSTGRES_CONTAINER", "sme_platform_dev-postgres-1")
POSTGRES_DB = os.environ.get("POSTGRES_DB", "sme_platform_dev")
POSTGRES_USER = os.environ.get("POSTGRES_MIGRATOR_USER", "platform_migrator")


def request(method: str, path: str, token: str | None, body: Any = None) -> tuple[int, dict, bytes]:
    url = f"{KC_URL}{path}"
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        if isinstance(body, dict) and body.get("__form__"):
            data = urllib.parse.urlencode(body["__form__"]).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def admin_token() -> str:
    code, _, raw = request(
        "POST",
        "/realms/master/protocol/openid-connect/token",
        None,
        {"__form__": {
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": ADMIN_USER,
            "password": ADMIN_PASSWORD,
        }},
    )
    if code != 200:
        raise SystemExit(f"Admin login failed: {code} {raw!r}")
    return json.loads(raw)["access_token"]


def ensure_realm(token: str) -> None:
    code, _, _ = request("GET", f"/admin/realms/{REALM}", token)
    if code == 200:
        print(f"realm {REALM}: exists")
        return
    code, _, raw = request(
        "POST",
        "/admin/realms",
        token,
        {
            "realm": REALM,
            "enabled": True,
            "accessTokenLifespan": 900,
            "ssoSessionIdleTimeout": 3600,
            "sslRequired": "none",
            "registrationAllowed": False,
        },
    )
    if code not in (201, 409):
        raise SystemExit(f"Realm create failed: {code} {raw!r}")
    print(f"realm {REALM}: created")


def ensure_client(token: str) -> None:
    code, _, raw = request(
        "GET",
        f"/admin/realms/{REALM}/clients?clientId={urllib.parse.quote(CLIENT_ID)}",
        token,
    )
    if code != 200:
        raise SystemExit(f"Client list failed: {code} {raw!r}")
    existing = json.loads(raw)
    body = {
        "clientId": CLIENT_ID,
        "enabled": True,
        "publicClient": True,
        "standardFlowEnabled": True,
        "directAccessGrantsEnabled": True,
        "implicitFlowEnabled": False,
        "serviceAccountsEnabled": False,
        "redirectUris": [f"{APP_ORIGIN}/api/auth/callback"],
        "webOrigins": [APP_ORIGIN],
        "attributes": {
            "pkce.code.challenge.method": "S256",
            "post.logout.redirect.uris": f"{APP_ORIGIN}/login",
        },
        "protocolMappers": [
            {
                "name": "backend-audience",
                "protocol": "openid-connect",
                "protocolMapper": "oidc-audience-mapper",
                "consentRequired": False,
                "config": {
                    "included.client.audience": AUDIENCE,
                    "access.token.claim": "true",
                    "id.token.claim": "false",
                },
            }
        ],
    }
    if existing:
        kc_id = existing[0]["id"]
        code, _, raw = request("PUT", f"/admin/realms/{REALM}/clients/{kc_id}", token, body)
        if code not in (200, 204):
            raise SystemExit(f"Client update failed: {code} {raw!r}")
        print(f"client {CLIENT_ID}: updated")
    else:
        code, _, raw = request("POST", f"/admin/realms/{REALM}/clients", token, body)
        if code not in (201, 409):
            raise SystemExit(f"Client create failed: {code} {raw!r}")
        print(f"client {CLIENT_ID}: created")


def ensure_user(token: str) -> str:
    code, _, raw = request(
        "GET",
        f"/admin/realms/{REALM}/users?username={urllib.parse.quote(STAFF_USERNAME)}&exact=true",
        token,
    )
    if code != 200:
        raise SystemExit(f"User list failed: {code} {raw!r}")
    users = json.loads(raw)
    if users:
        user_id = users[0]["id"]
        print(f"user {STAFF_USERNAME}: exists ({user_id})")
    else:
        code, headers, raw = request(
            "POST",
            f"/admin/realms/{REALM}/users",
            token,
            {
                "username": STAFF_USERNAME,
                "enabled": True,
                "emailVerified": True,
                "email": STAFF_EMAIL,
                "firstName": "Local",
                "lastName": "Owner",
                "requiredActions": [],
            },
        )
        if code not in (201, 409):
            raise SystemExit(f"User create failed: {code} {raw!r}")
        location = headers.get("Location") or headers.get("location")
        user_id = location.rsplit("/", 1)[-1]
        print(f"user {STAFF_USERNAME}: created ({user_id})")
    code, _, raw = request(
        "PUT",
        f"/admin/realms/{REALM}/users/{user_id}/reset-password",
        token,
        {"type": "password", "value": STAFF_PASSWORD, "temporary": False},
    )
    if code not in (200, 204):
        raise SystemExit(f"Password set failed: {code} {raw!r}")
    print(f"user {STAFF_USERNAME}: password set")
    return user_id


def psql(sql: str) -> str:
    result = subprocess.run(
        [
            "docker", "exec", "-e", f"PGPASSWORD={os.environ['POSTGRES_MIGRATOR_PASSWORD']}",
            POSTGRES_CONTAINER, "psql", "-v", "ON_ERROR_STOP=1", "-tAX",
            "-U", POSTGRES_USER, "-d", POSTGRES_DB, "-c", sql,
        ],
        check=False, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"psql failed: {result.stderr.strip()} (sql={sql!r})")
    return result.stdout.strip()


def seed_tenant(kc_user_id: str) -> None:
    issuer = f"{KC_URL}/realms/{REALM}"
    existing_business = psql(f"SELECT id FROM businesses WHERE id='{BUSINESS_ID}'")
    if not existing_business:
        psql(
            "INSERT INTO businesses(id,name,timezone,configuration_version,updated_at) "
            f"VALUES ('{BUSINESS_ID}','Local tenant','UTC','1',now())"
        )
        print(f"business {BUSINESS_ID}: created")
    else:
        print(f"business {BUSINESS_ID}: exists")

    existing_user = psql(
        f"SELECT id FROM app_users WHERE issuer='{issuer}' AND subject='{kc_user_id}'"
    )
    if existing_user:
        user_row_id = existing_user
        print(f"app_users row: exists ({user_row_id})")
    else:
        psql(
            "INSERT INTO app_users(id,issuer,subject,updated_at) "
            f"VALUES (gen_random_uuid(),'{issuer}','{kc_user_id}',now())"
        )
        user_row_id = psql(
            f"SELECT id FROM app_users WHERE issuer='{issuer}' AND subject='{kc_user_id}'"
        )
        print(f"app_users row: created ({user_row_id})")

    has_membership = psql(
        f"SELECT 1 FROM business_memberships "
        f"WHERE business_id='{BUSINESS_ID}' AND user_id='{user_row_id}'"
    )
    if not has_membership:
        psql(
            "INSERT INTO business_memberships(business_id,id,user_id,role,updated_at) "
            f"VALUES ('{BUSINESS_ID}',gen_random_uuid(),'{user_row_id}','OWNER',now())"
        )
        print(f"business_memberships: OWNER granted on {BUSINESS_ID}")
    else:
        print(f"business_memberships: already present")


def main() -> int:
    token = admin_token()
    ensure_realm(token)
    ensure_client(token)
    user_id = ensure_user(token)
    seed_tenant(user_id)
    print("\nLogin: {}/realms/{}/account".format(KC_URL, REALM))
    print(f"Dashboard: {APP_ORIGIN}")
    print(f"  user: {STAFF_USERNAME}  pass: {STAFF_PASSWORD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
