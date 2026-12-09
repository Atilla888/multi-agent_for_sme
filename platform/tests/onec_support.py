"""Fixtures for the 1C integration tests: a CommerceML package and a mocked OData base."""

import base64
import io
import json
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

FIXTURES = Path(__file__).parent / "fixtures" / "onec"
COMMERCEML = FIXTURES / "commerceml"
ODATA_BASE = "https://1c.example.kz/trade"
ODATA_USER = "exchange"
ODATA_PASSWORD = "s3cret-пароль"


def package_files() -> list[tuple[str, bytes]]:
    return [
        (name, (COMMERCEML / name).read_bytes())
        for name in ("import0_1.xml", "offers0_1.xml", "orders.xml")
    ]


def package_zip() -> bytes:
    """The archive 1C uploads in the site exchange (import, offers and order documents)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in package_files():
            archive.writestr(name, data)
        archive.writestr("import_files/c0/c0ffee00.jpg", b"\xff\xd8\xff not really a jpeg")
    return buffer.getvalue()


class ODataMock:
    """Serves ut11.json like a published УТ 11 base: JSON, $top/$skip paging, basic auth."""

    def __init__(self, data: dict[str, list[dict[str, object]]] | None = None) -> None:
        self.data = data or json.loads((FIXTURES / "odata" / "ut11.json").read_text("utf-8"))
        self.requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        expected = "Basic " + base64.b64encode(f"{ODATA_USER}:{ODATA_PASSWORD}".encode()).decode()
        if request.headers.get("authorization") != expected:
            return httpx.Response(401, text="Unauthorized")
        path = unquote(urlparse(str(request.url)).path)
        prefix = "/trade/odata/standard.odata/"
        if not path.startswith(prefix):
            return httpx.Response(404)
        entity_set = path[len(prefix) :]
        if entity_set not in self.data:
            return httpx.Response(404, json={"odata.error": {"code": "-1"}})
        rows = self.data[entity_set]
        params = request.url.params
        if params.get("$format") != "json":
            return httpx.Response(400)
        skip, top = int(params.get("$skip", "0")), int(params.get("$top", "1000"))
        return httpx.Response(
            200,
            json={
                "odata.metadata": f"{ODATA_BASE}/odata/standard.odata/$metadata#{entity_set}",
                "value": rows[skip : skip + top],
            },
        )
