"""Owner-side 1C connection settings and secret resolution.

The database row keeps only non-secret settings plus a *reference* to the password
(``env:ONEC_<NAME>``); the value is read from the environment (or a secret store that
injects environment variables) at sync time, held as ``SecretStr`` and never logged,
stored or returned by the API. Only ``ONEC_``-prefixed variables can be referenced, so an
owner cannot make the server read ``DATABASE_URL`` or provider keys.
"""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from platform_backend.integrations.onec.mapping import MappingOptions
from platform_backend.integrations.onec.models import OneCError
from platform_backend.integrations.onec.odata import ODataProfile

SECRET_REFERENCE = re.compile(r"^env:(ONEC_[A-Z0-9_]{1,64})$")


class ConnectionSettings(BaseModel):
    """What an owner configures. Stored in ``erp_connections`` (secret by reference only)."""

    model_config = ConfigDict(extra="forbid")

    transport: Literal["COMMERCEML", "ODATA"] = "COMMERCEML"
    base_url: str | None = Field(default=None, max_length=500)
    username: str | None = Field(default=None, max_length=200)
    secret_reference: str | None = Field(default=None, max_length=80)
    price_type: str | None = Field(default=None, max_length=200)
    warehouses: list[str] = Field(default_factory=list, max_length=100)
    default_currency: str = Field(default="KZT", pattern=r"^[A-Z]{3}$")
    documents_since_days: int = Field(default=365, ge=1, le=3660)
    import_documents: bool = True
    odata_profile: ODataProfile = Field(default_factory=ODataProfile)
    enabled: bool = True

    @field_validator("secret_reference")
    @classmethod
    def _reference(cls, value: str | None) -> str | None:
        if value is not None and not SECRET_REFERENCE.fullmatch(value):
            raise ValueError("secret_reference must look like env:ONEC_SHOP_PASSWORD")
        return value

    def mapping_options(self) -> MappingOptions:
        return MappingOptions(
            default_currency=self.default_currency,
            price_type=self.price_type,
            warehouses=tuple(self.warehouses),
            import_documents=self.import_documents,
        )

    def stored_settings(self) -> dict[str, object]:
        """The JSON kept in ``erp_connections.settings`` (no URL/user/secret there)."""
        return self.model_dump(
            mode="json",
            exclude={"transport", "base_url", "username", "secret_reference", "enabled"},
        )


def resolve_secret(reference: str | None) -> SecretStr:
    match = SECRET_REFERENCE.fullmatch(reference or "")
    if match is None:
        raise OneCError("The 1C connection has no valid secret reference")
    value = os.environ.get(match.group(1))
    if not value:
        raise OneCError(f"Secret {match.group(1)} is not set in the server environment")
    return SecretStr(value)


def _flag(name: str) -> bool:
    return os.environ.get(name, "false").strip().lower() == "true"


def validate_base_url(url: str) -> str:
    """HTTPS only (HTTP with ONEC_ALLOW_LOCAL_HTTP), no embedded credentials, and no
    private, loopback or link-local targets unless ONEC_ALLOW_PRIVATE_NETWORK is set."""
    parsed = urlparse(url)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise OneCError("The 1C URL must not contain credentials, a query or a fragment")
    if not parsed.hostname or parsed.scheme not in {"https", "http"}:
        raise OneCError("The 1C URL must be an absolute https:// address")
    if parsed.scheme == "http" and not _flag("ONEC_ALLOW_LOCAL_HTTP"):
        raise OneCError("The 1C URL must use HTTPS")
    if not _flag("ONEC_ALLOW_PRIVATE_NETWORK"):
        try:
            addresses = {str(info[4][0]) for info in socket.getaddrinfo(parsed.hostname, None)}
        except OSError as exc:
            raise OneCError("The 1C host name does not resolve") from exc
        for address in addresses:
            ip = ipaddress.ip_address(address.split("%", 1)[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise OneCError("The 1C URL points to a private or local network address")
    return url.rstrip("/")
