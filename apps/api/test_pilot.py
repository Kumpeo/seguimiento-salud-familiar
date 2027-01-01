from datetime import UTC, datetime

import pytest

from apps.api.accounts import new_totp_secret, totp_code, totp_uri, verify_totp
from apps.api.main import create_pilot_app


def test_pilot_requires_configuration(monkeypatch):
    monkeypatch.delenv("SALUD_RECORDS_DSN", raising=False)
    with pytest.raises(RuntimeError, match="SALUD_RECORDS_DSN"):
        create_pilot_app()


def test_pilot_publishes_login_and_hides_medical_access(monkeypatch):
    monkeypatch.setenv("SALUD_RECORDS_DSN", "postgresql://127.0.0.1/no-se-usa")
    paths = {route.path for route in create_pilot_app().routes}
    assert "/api/v1/sesion" in paths
    assert "/api/v1/expedientes/{patient_id}" in paths
    assert not any("shares" in path for path in paths)


def test_totp_matches_rfc6238_vector():
    # RFC 6238, anexo B: clave ASCII "12345678901234567890", T = 59 s -> 94287082 (8 dígitos).
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp_code(secret, 1) == "287082"


def test_totp_window_and_replay():
    secret = new_totp_secret()
    now = datetime(2026, 12, 16, 12, 0, 15, tzinfo=UTC)
    step = int(now.timestamp()) // 30
    assert verify_totp(secret, totp_code(secret, step), now) == step
    assert verify_totp(secret, totp_code(secret, step - 1), now) == step - 1
    assert verify_totp(secret, totp_code(secret, step - 2), now) is None
    assert verify_totp(secret, totp_code(secret, step), now, last_step=step) is None
    assert verify_totp(secret, "12345", now) is None
    assert verify_totp(secret, None, now) is None


def test_totp_uri_is_readable_by_authenticator_apps():
    uri = totp_uri("ABC", "jorge")
    assert uri.startswith("otpauth://totp/Salud%20Familiar%3Ajorge?secret=ABC&issuer=Salud%20Familiar")
