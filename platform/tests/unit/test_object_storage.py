"""S3PrivateStore against a stubbed S3 client (no network)."""

from io import BytesIO

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from platform_backend.knowledge.contracts import KnowledgeCode, KnowledgeFailure
from platform_backend.knowledge.storage import S3PrivateStore

ENDPOINT = "https://account.r2.cloudflarestorage.com"


def _store():
    client = boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id="key",
        aws_secret_access_key="secret",  # noqa: S106 - stubbed client, no network
        region_name="auto",
    )
    return S3PrivateStore(ENDPOINT, "key", "secret", "bucket", client=client), Stubber(client)


def _body(data: bytes) -> StreamingBody:
    return StreamingBody(BytesIO(data), len(data))


@pytest.mark.parametrize(
    "endpoint", ["http://account.r2.cloudflarestorage.com", "ftp://x", "account.example"]
)
def test_remote_endpoint_must_use_https(endpoint):
    with pytest.raises(ValueError, match="HTTPS"):
        S3PrivateStore(endpoint, "key", "secret", "bucket")


def test_missing_credentials_rejected():
    with pytest.raises(ValueError, match="required"):
        S3PrivateStore(ENDPOINT, "", "secret", "bucket")


def test_local_http_endpoint_allowed():
    store = S3PrivateStore("http://127.0.0.1:9000", "key", "secret", "bucket")
    assert store.bucket == "bucket"


def test_put_without_versioning_returns_none():
    store, stub = _store()
    stub.add_response(
        "put_object",
        {"ETag": '"x"'},
        {"Bucket": "bucket", "Key": "business/a", "Body": b"abc", "ContentType": "text/plain"},
    )
    with stub:
        assert store.put("business/a", b"abc", "text/plain") is None
    stub.assert_no_pending_responses()


def test_put_returns_version_when_present():
    store, stub = _store()
    stub.add_response("put_object", {"VersionId": "v1"})
    with stub:
        assert store.put("business/a", b"abc", "text/plain") == "v1"


def test_put_failure_is_object_unavailable():
    store, stub = _store()
    stub.add_client_error("put_object", "AccessDenied", http_status_code=403)
    with stub, pytest.raises(KnowledgeFailure) as failure:
        store.put("business/a", b"abc", "text/plain")
    assert failure.value.code == KnowledgeCode.OBJECT_UNAVAILABLE


def test_read_verified_returns_exact_bytes():
    store, stub = _store()
    stub.add_response(
        "get_object", {"Body": _body(b"abc")}, {"Bucket": "bucket", "Key": "business/a"}
    )
    with stub:
        assert store.read_verified("business/a", 3) == b"abc"


@pytest.mark.parametrize("stored", [b"ab", b"abcd"])
def test_read_size_mismatch_is_integrity_failure(stored):
    store, stub = _store()
    stub.add_response("get_object", {"Body": _body(stored)})
    with stub, pytest.raises(KnowledgeFailure) as failure:
        store.read_verified("business/a", 3)
    assert failure.value.code == KnowledgeCode.OBJECT_INTEGRITY


def test_read_missing_object_is_object_unavailable():
    store, stub = _store()
    stub.add_client_error("get_object", "NoSuchKey", http_status_code=404)
    with stub, pytest.raises(KnowledgeFailure) as failure:
        store.read_verified("business/a", 3)
    assert failure.value.code == KnowledgeCode.OBJECT_UNAVAILABLE
