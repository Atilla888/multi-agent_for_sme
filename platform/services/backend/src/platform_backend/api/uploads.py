"""Owner onboarding: what the assistant knows (contract: docs/STORE_DATA_API.md).

* Tables (products + stock, sales history) -> store tables the agents' tools query. Never RAG.
* Shop rules (question + answer)          -> one RAG document each, searched by the agents.
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import unquote
from uuid import UUID
from xml.etree import ElementTree

from fastapi import APIRouter, Request, Response
from fastapi import Query as HttpQuery
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from platform_backend.api.reads import Principal, Services
from platform_backend.application.store_import import FileRejected, ImportKind
from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.knowledge.contracts import KnowledgeCode, KnowledgeFailure
from platform_backend.knowledge.embedding import LocalFastEmbed
from platform_backend.knowledge.service import KnowledgeService
from platform_backend.knowledge.storage import MinioPrivateStore
from platform_backend.security.policy import require_owner

router = APIRouter()
MAX_UPLOAD_BYTES = 26 * 1024 * 1024
MAX_ANSWER_CHARS = 20_000


def _rejected(code: str, status: int = 422, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=status, content={"code": code, **extra})


async def _body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise FileRejected("TOO_LARGE")
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise FileRejected("TOO_LARGE")
    return data


def _file_name(request: Request) -> str:
    return unquote(request.headers.get("x-filename", ""))[:200]


# -- tables ----------------------------------------------------------------------------------------


@router.post("/imports/{kind}/preview")
async def preview_import(
    request: Request, kind: ImportKind, scope: Principal, http: Services
) -> Any:
    try:
        data = await _body(request)
        with http.database.transaction(scope.business_id) as repository:
            require_owner(scope, repository)
            return repository.store_importer.preview(kind, data, _file_name(request))
    except FileRejected as rejected:
        return _rejected(rejected.code, **rejected.extra)


@router.post("/imports/{kind}")
async def run_import(
    request: Request,
    kind: ImportKind,
    scope: Principal,
    http: Services,
    mapping: Annotated[str | None, HttpQuery(max_length=2000)] = None,
) -> Any:
    chosen: dict[str, int] | None = None
    if mapping:
        try:
            raw = json.loads(mapping)
            chosen = {str(k): int(v) for k, v in raw.items() if v is not None}
        except (ValueError, TypeError, AttributeError) as exc:
            raise DomainFailure(ErrorCode.VALIDATION_ERROR, "Invalid column mapping") from exc
    try:
        data = await _body(request)
        with http.database.transaction(scope.business_id) as repository:
            require_owner(scope, repository)
            result = repository.store_importer.run(
                kind, data, _file_name(request), chosen, scope.actor_scope
            )
    except FileRejected as rejected:
        return _rejected(rejected.code, **rejected.extra)
    return {
        "kind": result.kind,
        "rows": result.rows,
        "imported": result.imported,
        "created": result.created,
        "updated": result.updated,
        "skipped": result.skipped,
        "skipped_total": result.skipped_total,
    }


@router.get("/imports")
def import_history(scope: Principal, http: Services) -> dict[str, Any]:
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
        rows = repository.knowledge.connection.execute(
            "SELECT detail, created_at FROM audit_logs WHERE business_id=%s "
            "AND event_type='DATA_IMPORTED' AND detail ? 'imported' "
            "ORDER BY created_at DESC LIMIT 20",
            (scope.business_id,),
        ).fetchall()
    return {
        "items": [
            {
                "kind": row["detail"].get("kind", ""),
                "file_name": row["detail"].get("file_name", ""),
                "rows": int(row["detail"].get("rows", 0)),
                "imported": int(row["detail"].get("imported", 0)),
                "at": row["created_at"],
            }
            for row in rows
        ]
    }


@router.get("/assistant/knowledge")
def assistant_knowledge(scope: Principal, http: Services) -> dict[str, Any]:
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
        overview = repository.store_importer.overview()
        rules = repository.knowledge.connection.execute(
            "SELECT count(*) AS n FROM documents WHERE business_id=%s "
            "AND published_version_id IS NOT NULL AND revoked_at IS NULL",
            (scope.business_id,),
        ).fetchone()
    return {**overview, "rules": rules["n"] if rules else 0}


# -- shop rules (RAG) ------------------------------------------------------------------------------


class RuleBody(BaseModel):
    question: str
    answer: str


@lru_cache(maxsize=1)
def _knowledge(database_url: str) -> KnowledgeService:
    from platform_backend.repositories.postgres import PostgresDatabase

    store = MinioPrivateStore(
        endpoint=os.environ["MINIO_ENDPOINT"],
        access_key=os.environ["MINIO_APP_USER"],
        secret_key=os.environ["MINIO_APP_PASSWORD"],
        bucket=os.environ["MINIO_APP_BUCKET"],
        secure=os.environ.get("MINIO_SECURE", "false").lower() == "true",
    )
    return KnowledgeService(PostgresDatabase(database_url), store, LocalFastEmbed())


def knowledge_service(request: Request) -> KnowledgeService:
    configured = getattr(request.app.state, "knowledge_service", None)
    if configured is not None:
        return configured  # type: ignore[no-any-return]
    try:
        return _knowledge(os.environ["DATABASE_URL"])
    except KeyError as exc:
        raise DomainFailure(ErrorCode.DEPENDENCY_UNAVAILABLE, "Rule storage is not configured") from exc


def rule_text(question: str, answer: str) -> bytes:
    """What gets indexed: the question as a heading helps retrieval match customer wording."""
    return f"{question.strip()}\n\n{answer.strip()}\n".encode()


def split_rule_text(title: str, text: str) -> str:
    head, _, rest = text.partition("\n\n")
    return rest.strip() if head.strip() == title.strip() and rest else text.strip()


def looks_like_table(data: bytes) -> bool:
    """A CSV/spreadsheet export: most of the first lines split into the same 3+ columns."""
    try:
        lines = [line for line in data[:20_000].decode("utf-8-sig").splitlines() if line.strip()][:20]
    except UnicodeDecodeError:
        return False
    if len(lines) < 2:
        return False
    for delimiter in (",", ";", "\t"):
        width = lines[0].count(delimiter)
        if width >= 2 and sum(line.count(delimiter) == width for line in lines) >= 0.8 * len(lines):
            return True
    return False


def _check_rule(body: RuleBody) -> JSONResponse | None:
    if not body.question.strip() or len(body.question) > 200:
        return _rejected("EMPTY_QUESTION")
    if not body.answer.strip():
        return _rejected("EMPTY_ANSWER")
    if len(body.answer) > MAX_ANSWER_CHARS:
        return _rejected("TOO_LONG")
    if looks_like_table(body.answer.encode()):
        return _rejected("LOOKS_LIKE_TABLE")
    return None


def _failure(failure: KnowledgeFailure) -> DomainFailure:
    if failure.code in {KnowledgeCode.UNAUTHORIZED, KnowledgeCode.ACL_REJECTED}:
        return DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
    if failure.code is KnowledgeCode.CONFLICT:
        return DomainFailure(ErrorCode.STALE_STATE, "The rule changed; reload and try again")
    if failure.code is KnowledgeCode.EMPTY_CONTENT:
        return DomainFailure(ErrorCode.VALIDATION_ERROR, "EMPTY_ANSWER")
    return DomainFailure(ErrorCode.DEPENDENCY_UNAVAILABLE, "Rule processing is unavailable")


def _publish(
    service: KnowledgeService, scope: PrincipalContext, document_id: UUID, data: bytes, version: int
) -> None:
    staged = service.stage_version(scope, document_id, data, "text/plain")
    service.process_version(scope, staged.version_id)
    service.publish(scope, document_id, staged.version_id, version)


def _rule_rows(scope: PrincipalContext, http: Any, document_id: UUID | None = None) -> list[dict[str, Any]]:
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
        sql = (
            "SELECT d.id,d.title,d.version,d.updated_at,o.object_key,o.byte_size "
            "FROM documents d JOIN document_versions v ON v.business_id=d.business_id "
            "AND v.id=d.published_version_id JOIN object_records o ON o.business_id=v.business_id "
            "AND o.id=v.object_id WHERE d.business_id=%s AND d.revoked_at IS NULL"
        )
        params: tuple[Any, ...] = (scope.business_id,)
        if document_id is not None:
            sql += " AND d.id=%s"
            params += (document_id,)
        return repository.knowledge.connection.execute(sql + " ORDER BY d.created_at", params).fetchall()


def _rule_item(service: KnowledgeService, row: dict[str, Any]) -> dict[str, Any]:
    text = service._store.read_verified(row["object_key"], row["byte_size"]).decode("utf-8", "replace")
    return {
        "id": row["id"],
        "question": row["title"],
        "answer": split_rule_text(row["title"], text),
        "updated_at": row["updated_at"],
    }


@router.get("/rules")
def list_rules(request: Request, scope: Principal, http: Services) -> dict[str, Any]:
    service = knowledge_service(request)
    return {"items": [_rule_item(service, row) for row in _rule_rows(scope, http)]}


@router.post("/rules")
def create_rule(request: Request, body: RuleBody, scope: Principal, http: Services) -> Any:
    if (problem := _check_rule(body)) is not None:
        return problem
    service = knowledge_service(request)
    try:
        document_id = service.create_document(scope, body.question.strip(), "CUSTOMER")
        _publish(service, scope, document_id, rule_text(body.question, body.answer), 1)
    except KnowledgeFailure as failure:
        raise _failure(failure) from failure
    return _rule_item(service, _rule_rows(scope, http, document_id)[0])


@router.put("/rules/{rule_id}")
def update_rule(
    request: Request, rule_id: UUID, body: RuleBody, scope: Principal, http: Services
) -> Any:
    if (problem := _check_rule(body)) is not None:
        return problem
    service = knowledge_service(request)
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
        document = repository.knowledge.get_document(rule_id)
        if document is None or document["revoked_at"] is not None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        repository.knowledge.connection.execute(
            "UPDATE documents SET title=%s WHERE business_id=%s AND id=%s",
            (body.question.strip(), scope.business_id, rule_id),
        )
        version = document["version"]
    try:
        _publish(service, scope, rule_id, rule_text(body.question, body.answer), version)
    except KnowledgeFailure as failure:
        raise _failure(failure) from failure
    return _rule_item(service, _rule_rows(scope, http, rule_id)[0])


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(request: Request, rule_id: UUID, scope: Principal, http: Services) -> Response:
    service = knowledge_service(request)
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
        document = repository.knowledge.get_document(rule_id)
    if document is None:
        raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
    if document["revoked_at"] is None:
        try:
            service.revoke(scope, rule_id, document["version"])
        except KnowledgeFailure as failure:
            raise _failure(failure) from failure
    return Response(status_code=204)


def extract_text(data: bytes, file_name: str) -> str:
    """Plain text from .txt/.md (UTF-8 or Windows-1251) or .docx paragraphs."""
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as book:
                xml = book.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError) as exc:
            raise FileRejected("UNSUPPORTED_FILE") from exc
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        root = ElementTree.fromstring(xml)
        paragraphs = [
            "".join(node.text or "" for node in para.iter(f"{namespace}t"))
            for para in root.iter(f"{namespace}p")
        ]
        text = "\n".join(paragraphs)
    elif data.startswith(b"%PDF") or file_name.lower().endswith((".pdf", ".doc", ".xls", ".xlsx")):
        raise FileRejected("UNSUPPORTED_FILE")
    else:
        for encoding in ("utf-8-sig", "cp1251"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise FileRejected("UNSUPPORTED_FILE")
        if looks_like_table(data):
            raise FileRejected("LOOKS_LIKE_TABLE")
    text = re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
    if not text:
        raise FileRejected("EMPTY_ANSWER")
    if len(text) > MAX_ANSWER_CHARS:
        raise FileRejected("TOO_LONG")
    return text


@router.post("/rules/extract")
async def extract_rule_text(request: Request, scope: Principal, http: Services) -> Any:
    with http.database.transaction(scope.business_id) as repository:
        require_owner(scope, repository)
    try:
        return {"text": extract_text(await _body(request), _file_name(request))}
    except FileRejected as rejected:
        return _rejected(rejected.code)

