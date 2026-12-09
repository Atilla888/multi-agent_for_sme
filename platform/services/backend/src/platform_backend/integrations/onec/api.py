"""Staff-dashboard endpoints for the 1C integration. Owner only (``require_owner`` inside
the sync service); the password never appears in a request or a response."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi import Query as HttpQuery
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from platform_backend.api.reads import Principal, Services
from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.integrations.onec.commerceml import MAX_PACKAGE_BYTES
from platform_backend.integrations.onec.config import ConnectionSettings, validate_base_url
from platform_backend.integrations.onec.models import OneCError
from platform_backend.integrations.onec.odata import ODataProfile
from platform_backend.integrations.onec.sources import Loader, commerceml_loader, odata_loader
from platform_backend.integrations.onec.sync import OneCSyncService
from platform_backend.repositories.postgres import PostgresDatabase

router = APIRouter(prefix="/integrations/1c", tags=["1C integration"])

# Upload through the API is capped lower than the CLI; big bases should use OData or the CLI.
MAX_UPLOAD_BYTES = min(MAX_PACKAGE_BYTES, 64 * 1024 * 1024)


class Dto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SyncRunDto(Dto):
    id: UUID
    transport: str
    status: Literal["RUNNING", "SUCCEEDED", "PARTIAL", "FAILED"]
    counts: dict[str, Any]
    warnings: list[str]
    error_code: str | None
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


class SyncRunPageDto(Dto):
    items: list[SyncRunDto]


class ConnectionDto(Dto):
    transport: Literal["COMMERCEML", "ODATA"]
    base_url: str | None
    username: str | None
    secret_reference: str | None
    secret_available: bool
    price_type: str | None
    warehouses: list[str]
    default_currency: str
    documents_since_days: int
    import_documents: bool
    odata_profile: ODataProfile
    enabled: bool
    version: int


class ConnectionUpdateDto(Dto):
    settings: ConnectionSettings
    version: int | None = Field(default=None, description="null to create, else current")


def _service(database: PostgresDatabase) -> OneCSyncService:
    return OneCSyncService(database)


def _run_dto(row: dict[str, Any]) -> SyncRunDto:
    return SyncRunDto(
        id=row["id"],
        transport=row["transport"],
        status=row["status"],
        counts=row["counts"],
        warnings=row["warnings"],
        error_code=row["error_code"],
        error_message=row["error_message"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def _connection_dto(settings: ConnectionSettings, version: int) -> ConnectionDto:
    reference = settings.secret_reference
    available = bool(reference and os.environ.get(reference.removeprefix("env:")))
    return ConnectionDto(
        **settings.model_dump(exclude={"odata_profile"}),
        odata_profile=settings.odata_profile,
        secret_available=available,
        version=version,
    )


def _start(
    service: OneCSyncService,
    scope: PrincipalContext,
    transport: str,
    load: Loader,
    settings: ConnectionSettings,
    background: BackgroundTasks,
) -> SyncRunDto:
    run_id = service.start_run(scope, transport)
    background.add_task(service.execute, scope, run_id, load, settings.mapping_options())
    return _run_dto(service.get_run(scope, run_id))


@router.get("/connection", response_model=ConnectionDto)
def get_connection(scope: Principal, http: Services) -> ConnectionDto:
    found = _service(http.database).get_connection(scope)
    if found is None:
        raise DomainFailure(ErrorCode.NOT_FOUND, "1C is not connected yet")
    return _connection_dto(*found)


@router.put("/connection", response_model=ConnectionDto)
def save_connection(body: ConnectionUpdateDto, scope: Principal, http: Services) -> ConnectionDto:
    settings = body.settings
    if settings.base_url:
        try:
            settings = settings.model_copy(
                update={"base_url": validate_base_url(settings.base_url)}
            )
        except OneCError as exc:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, str(exc)) from exc
    version = _service(http.database).save_connection(scope, settings, body.version)
    return _connection_dto(settings, version)


@router.post("/sync", response_model=SyncRunDto, status_code=202)
def sync_from_odata(scope: Principal, http: Services, background: BackgroundTasks) -> SyncRunDto:
    """Pull the catalogue, prices, stock and sales documents from the configured 1C base."""
    service = _service(http.database)
    found = service.get_connection(scope)
    if found is None or found[0].transport != "ODATA" or not found[0].enabled:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "No enabled 1C OData connection")
    settings = found[0]
    return _start(service, scope, "ODATA", odata_loader(settings), settings, background)


@router.post("/import", response_model=SyncRunDto, status_code=202)
async def import_commerceml(
    request: Request,
    scope: Principal,
    http: Services,
    background: BackgroundTasks,
    filename: Annotated[str, HttpQuery(min_length=1, max_length=200)] = "package.zip",
) -> SyncRunDto:
    """Upload a CommerceML package (``.zip`` from 1C, or one ``.xml``) as the request body."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "The package is too large")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_UPLOAD_BYTES:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "The package is too large")
    if not body:
        raise DomainFailure(ErrorCode.VALIDATION_ERROR, "The package is empty")
    service = _service(http.database)

    def start() -> SyncRunDto:
        found = service.get_connection(scope)
        settings = found[0] if found else ConnectionSettings()
        load = commerceml_loader([(filename, bytes(body))])
        return _start(service, scope, "COMMERCEML", load, settings, background)

    return await run_in_threadpool(start)


@router.get("/sync-runs", response_model=SyncRunPageDto)
def sync_runs(
    scope: Principal,
    http: Services,
    limit: Annotated[int, HttpQuery(ge=1, le=100)] = 20,
) -> SyncRunPageDto:
    rows = _service(http.database).list_runs(scope, limit)
    return SyncRunPageDto(items=[_run_dto(row) for row in rows])


@router.get("/sync-runs/{run_id}", response_model=SyncRunDto)
def sync_run(run_id: UUID, scope: Principal, http: Services) -> SyncRunDto:
    return _run_dto(_service(http.database).get_run(scope, run_id))


@router.post("/orders/export")
def export_orders(
    scope: Principal,
    http: Services,
    mark_exported: bool = True,
    include_already_exported: bool = False,
) -> Response:
    """Confirmed platform orders as a CommerceML document file to load into 1C."""
    data, count = _service(http.database).export_orders(
        scope, mark_exported=mark_exported, include_already_exported=include_already_exported
    )
    return Response(
        content=data,
        media_type="application/xml; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="orders.xml"',
            "X-Exported-Orders": str(count),
        },
    )
