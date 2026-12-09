"""Snapshot loaders for the two transports. Loaders run inside the sync run, so a source
error (bad file, unreachable 1C, wrong password) is recorded on the run, not raised."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import httpx

from platform_backend.integrations.onec.commerceml import read_package
from platform_backend.integrations.onec.config import (
    ConnectionSettings,
    resolve_secret,
    validate_base_url,
)
from platform_backend.integrations.onec.models import OneCError, OneCSnapshot
from platform_backend.integrations.onec.odata import ODataClient, read_odata

Loader = Callable[[], OneCSnapshot]


def commerceml_loader(files: Sequence[tuple[str, bytes]]) -> Loader:
    def load() -> OneCSnapshot:
        return read_package(files)

    return load


def odata_loader(
    settings: ConnectionSettings, *, transport: httpx.BaseTransport | None = None
) -> Loader:
    def load() -> OneCSnapshot:
        if not settings.base_url or not settings.username:
            raise OneCError("The 1C OData connection has no URL or user name")
        base_url = validate_base_url(settings.base_url)
        password = resolve_secret(settings.secret_reference)
        since = (datetime.now(UTC) - timedelta(days=settings.documents_since_days)).date()
        with ODataClient(base_url, settings.username, password, transport=transport) as client:
            return read_odata(
                client,
                settings.odata_profile,
                price_type_name=settings.price_type,
                documents_since=since,
                include_documents=settings.import_documents,
            )

    return load
