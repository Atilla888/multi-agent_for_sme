"""Staff-dashboard HTTP endpoints for the 1C integration (real DB, signed staff tokens)."""

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from platform_backend.api.app import create_app
from platform_backend.api.configuration import HttpServices, HttpSettings
from platform_backend.security.oidc import StaffIdentityService
from tests.onec_support import COMMERCEML, ODATA_BASE, ODATA_USER, package_zip
from tests.security.test_identity import _b64, token, verifier
from tests.support import seed_tenant

pytestmark = [pytest.mark.postgres, pytest.mark.integration]


@pytest.fixture()
def api(admin_connection, runtime_url):
    owner = seed_tenant(admin_connection)
    operator = seed_tenant(admin_connection, role="OPERATOR")
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_numbers()
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "engineering-key",
                "use": "sig",
                "alg": "RS256",
                "n": _b64(public.n),
                "e": _b64(public.e),
            }
        ]
    }
    http = HttpServices(
        HttpSettings(
            DATABASE_URL=runtime_url,
            OIDC_ISSUER="https://issuer.example.invalid",
            OIDC_AUDIENCE="business-api",
        )
    )
    http.verifier = verifier(jwks)
    http.identity = StaffIdentityService(http.database, http.verifier)
    client = TestClient(create_app(http))

    def headers(tenant):
        return {
            "Authorization": f"Bearer {token(private, tenant.user_id)}",
            "X-Business-ID": str(tenant.business_id),
        }

    return client, headers(owner), headers(operator)


def test_owner_uploads_package_and_reads_run_status(api) -> None:
    client, owner, _ = api
    response = client.post(
        "/integrations/1c/import?filename=import0_1.zip",
        content=package_zip(),
        headers={**owner, "Content-Type": "application/zip"},
    )
    assert response.status_code == 202
    run_id = response.json()["id"]
    assert response.json()["status"] == "RUNNING"

    status = client.get(f"/integrations/1c/sync-runs/{run_id}", headers=owner)
    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "PARTIAL"  # background task ran after the response
    assert body["counts"]["products"]["created"] == 7
    assert any("Возврат" in w or "not an order" in w for w in body["warnings"])

    runs = client.get("/integrations/1c/sync-runs?limit=5", headers=owner).json()["items"]
    assert [run["id"] for run in runs] == [run_id]
    products = client.get("/products?q=Nike", headers=owner).json()["items"]
    assert {item["name"] for item in products} >= {"Кроссовки Nike Air Max 90 (42, белый)"}


def test_malformed_upload_is_a_failed_run(api) -> None:
    client, owner, _ = api
    broken = (COMMERCEML / "import0_1.xml").read_bytes()[:900]
    run_id = client.post(
        "/integrations/1c/import?filename=import.xml", content=broken, headers=owner
    ).json()["id"]
    body = client.get(f"/integrations/1c/sync-runs/{run_id}", headers=owner).json()
    assert (body["status"], body["error_code"]) == ("FAILED", "INVALID_SOURCE")
    assert body["error_message"].startswith("import.xml: malformed XML")


def test_connection_settings_never_expose_a_password(api, monkeypatch) -> None:
    client, owner, _ = api
    monkeypatch.setenv("ONEC_ALLOW_PRIVATE_NETWORK", "true")
    monkeypatch.setenv("ONEC_API_TEST_PASSWORD", "very-secret")
    payload = {
        "settings": {
            "transport": "ODATA",
            "base_url": ODATA_BASE,
            "username": ODATA_USER,
            "secret_reference": "env:ONEC_API_TEST_PASSWORD",
            "price_type": "Розничная",
        },
        "version": None,
    }
    saved = client.put("/integrations/1c/connection", json=payload, headers=owner)
    assert saved.status_code == 200
    assert saved.json()["secret_available"] is True and saved.json()["version"] == 1
    read = client.get("/integrations/1c/connection", headers=owner)
    assert "very-secret" not in read.text
    stale = client.put("/integrations/1c/connection", json=payload, headers=owner)
    assert stale.status_code == 409
    with_password = {"settings": {**payload["settings"], "password": "x"}, "version": 1}
    assert (
        client.put("/integrations/1c/connection", json=with_password, headers=owner).status_code
        == 422
    )
    bad_reference = {
        "settings": {**payload["settings"], "secret_reference": "env:DATABASE_URL"},
        "version": 1,
    }
    assert (
        client.put("/integrations/1c/connection", json=bad_reference, headers=owner).status_code
        == 422
    )


def test_sync_requires_an_odata_connection(api) -> None:
    client, owner, _ = api
    response = client.post("/integrations/1c/sync", headers=owner)
    assert response.status_code == 422


def test_operator_cannot_use_1c_endpoints(api) -> None:
    client, _, operator = api
    assert client.get("/integrations/1c/sync-runs", headers=operator).status_code == 403
    response = client.post("/integrations/1c/import", content=package_zip(), headers=operator)
    assert response.status_code == 403
    assert client.post("/integrations/1c/orders/export", headers=operator).status_code == 403


def test_export_returns_commerceml(api) -> None:
    client, owner, _ = api
    response = client.post("/integrations/1c/orders/export?mark_exported=false", headers=owner)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    assert response.headers["x-exported-orders"] == "0"
    assert "КоммерческаяИнформация" in response.text
