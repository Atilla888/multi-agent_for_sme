"""Private S3-compatible object adapter (Cloudflare R2); no public or presigned URL API."""

from typing import Any, Protocol
from urllib.parse import urlsplit

from platform_backend.knowledge.contracts import KnowledgeCode, KnowledgeFailure

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class PrivateObjectStore(Protocol):
    bucket: str

    def put(self, key: str, data: bytes, media_type: str) -> str | None: ...

    def read_verified(self, key: str, size: int) -> bytes: ...


class S3PrivateStore:
    """Stores document bytes in a private bucket of an S3-compatible service.

    The production target is Cloudflare R2 (endpoint https://<account_id>.r2.cloudflarestorage.com,
    region "auto"). Plain HTTP is accepted only for a local test endpoint.
    """

    def __init__(
        self,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
        *,
        region: str = "auto",
        client: Any | None = None,
    ) -> None:
        if not endpoint_url or not access_key_id or not secret_access_key or not bucket:
            raise ValueError("S3 endpoint, credentials and bucket are required")
        parts = urlsplit(endpoint_url)
        if parts.scheme != "https" and not (
            parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS
        ):
            raise ValueError("S3 endpoint must use HTTPS")
        self.bucket = bucket
        if client is None:
            import boto3  # type: ignore[import-untyped]
            from botocore.config import Config  # type: ignore[import-untyped]

            client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                region_name=region,
                config=Config(
                    signature_version="s3v4",
                    connect_timeout=5,
                    read_timeout=30,
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        self._client = client

    def put(self, key: str, data: bytes, media_type: str) -> str | None:
        try:
            response = self._client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=media_type
            )
        except Exception as exc:
            raise KnowledgeFailure(
                KnowledgeCode.OBJECT_UNAVAILABLE, "Object upload unavailable"
            ) from exc
        # R2 has no object versioning, so the version id is normally absent.
        version_id = response.get("VersionId")
        return str(version_id) if version_id else None

    def read_verified(self, key: str, size: int) -> bytes:
        try:
            response = self._client.get_object(Bucket=self.bucket, Key=key)
            body = response["Body"]
            try:
                data: bytes = body.read(size + 1)
            finally:
                body.close()
        except Exception as exc:
            raise KnowledgeFailure(
                KnowledgeCode.OBJECT_UNAVAILABLE, "Object read unavailable"
            ) from exc
        if len(data) != size:
            raise KnowledgeFailure(KnowledgeCode.OBJECT_INTEGRITY, "Object size mismatch")
        return data
