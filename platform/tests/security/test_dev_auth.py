import pytest

from platform_backend.domain.errors import DomainFailure
from platform_backend.security.oidc import DevTokenVerifier

TOKEN = "x" * 40


def test_dev_token_maps_to_configured_user() -> None:
    claims = DevTokenVerifier(TOKEN, "http://issuer", "sub-1").verify_access_token(TOKEN)
    assert (claims["iss"], claims["sub"]) == ("http://issuer", "sub-1")
    assert claims["exp"] > claims["iat"]


def test_wrong_dev_token_is_rejected() -> None:
    with pytest.raises(DomainFailure):
        DevTokenVerifier(TOKEN, "http://issuer", "sub-1").verify_access_token("y" * 40)


def test_short_dev_token_is_refused() -> None:
    with pytest.raises(ValueError):
        DevTokenVerifier("short", "http://issuer", "sub-1")
