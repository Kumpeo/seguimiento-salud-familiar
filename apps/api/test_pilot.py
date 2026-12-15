from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from apps.api.identity import API_AUDIENCE, WEB_CLIENT, TokenVerifier
from apps.api.main import create_pilot_app

ISSUER = "http://127.0.0.1:8080/realms/salud-familiar-piloto"


@pytest.fixture
def pilot(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.PyJWK.from_dict({
        **jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True),
        "kid": "test-key",
    })
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_keys", lambda self: [jwk])
    monkeypatch.setenv("SALUD_RECORDS_DSN", "unused-by-test")
    monkeypatch.setenv("SALUD_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("SALUD_OIDC_MFA_ACR", "2")
    from apps.api import record_repository
    from apps.api.access_policy import Patient
    from apps.api.records import RecordAccess

    patient = Patient("synthetic", "household", False, "owner")
    monkeypatch.setattr(record_repository, "lookup_record", lambda dsn, subject, record_id: (
        RecordAccess("household", patient) if record_id == patient.id else None
    ))
    monkeypatch.setattr(record_repository, "audit_record_read", lambda *args: None)
    return TestClient(create_pilot_app()), key


def test_pilot_requires_configuration(monkeypatch):
    monkeypatch.delenv("SALUD_RECORDS_DSN", raising=False)
    with pytest.raises(RuntimeError, match="SALUD_RECORDS_DSN"):
        create_pilot_app()


def test_generic_acr_does_not_enable_records():
    with pytest.raises(ValueError, match="ACR"):
        TokenVerifier(ISSUER, "1")


@pytest.mark.parametrize(("override", "expected"), [
    ({}, 200),
    ({"acr": "1"}, 401),
    ({"acr": None}, 401),
    ({"aud": "account"}, 401),
    ({"azp": "other-client"}, 401),
    ({"typ": "ID"}, 401),
    ({"exp": 1}, 401),
    ({"iss": "https://elsewhere.invalid"}, 401),
    ({"sub": "another-user"}, 404),
])
def test_pilot_route_validates_access_token(pilot, override, expected):
    client, key = pilot
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER, "aud": API_AUDIENCE, "azp": WEB_CLIENT, "acr": "2",
        "typ": "Bearer", "sub": "owner", "iat": now, "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims | override, key, algorithm="RS256", headers={"kid": "test-key"})
    assert client.get("/api/v1/expedientes/synthetic", headers={"Authorization": f"Bearer {token}"}).status_code == expected


def test_internal_jwks_url_keeps_public_issuer():
    verifier = TokenVerifier(
        "https://salud.ejemplo.ts.net:8443/realms/salud-familiar", "2",
        "http://keycloak:8080/realms/salud-familiar/protocol/openid-connect/certs",
    )
    assert verifier.issuer == "https://salud.ejemplo.ts.net:8443/realms/salud-familiar"
    assert verifier.keys.uri == "http://keycloak:8080/realms/salud-familiar/protocol/openid-connect/certs"


@pytest.mark.parametrize("jwks_url", ["ftp://keycloak/certs", "http://user@keycloak/certs", "http:///certs"])
def test_invalid_jwks_url_is_rejected(jwks_url):
    with pytest.raises(ValueError, match="llaves"):
        TokenVerifier(ISSUER, "2", jwks_url)
