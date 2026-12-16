"""Ingreso propio con PostgreSQL: contraseña, bloqueo, sesión, TOTP y alta del hogar.

Se ejecuta solo con SALUD_TEST_DSN apuntando a una base desechable.
"""

import os
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.accounts import SessionAuthenticator, accounts_router, totp_code
from apps.api.cuentas import setup_household
from apps.api.households import household_router
from apps.api.migrate_records import migrate

DSN = os.environ.get("SALUD_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="Requiere SALUD_TEST_DSN con una base desechable")
CLAVE = "una clave larga de prueba"


class Clock:
    def __init__(self):
        self.now = datetime.now(UTC)

    def __call__(self):
        return self.now


@pytest.fixture(scope="module")
def setup():
    migrate(DSN)
    clock = Clock()
    app = FastAPI()
    app.include_router(accounts_router(DSN, now=clock))
    app.include_router(household_router(DSN, SessionAuthenticator(DSN)))
    return TestClient(app), clock


def login(client, user, password=CLAVE, code=None):
    body = {"usuario": user, "clave": password}
    if code:
        body["codigo"] = code
    return client.post("/api/v1/sesion", json=body)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_household_setup_and_session(setup):
    client, _ = setup
    tag = uuid.uuid4().hex[:6]
    a, b = f"ana{tag}", f"beto{tag}"
    setup_household(DSN, f"familia-{tag}", [(a, "Ana", CLAVE), (b, "Beto", CLAVE)])
    with pytest.raises(ValueError):
        setup_household(DSN, f"familia-{tag}", [(f"x{tag}", "X", CLAVE)])

    response = login(client, a.upper())
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["token"]
    assert response.json()["nombre"] == "Ana"

    household = client.get("/api/v1/hogar", headers=bearer(token)).json()
    assert household["role"] == "admin"
    # Cada adulto tiene todos los permisos sobre el expediente del otro.
    assert {tuple(sorted(r["permissions"])) for r in household["records"]} == {
        ("audit", "document", "read", "report", "share", "write")
    }

    # Un hijo creado desde la web queda con ambos adultos como representantes.
    minor = client.post("/api/v1/hogar/expedientes", headers=bearer(token), json={
        "id": f"hijo-{tag}", "display_name": "Hijo", "is_minor": True, "birth_date": "2015-05-05",
    })
    assert minor.status_code == 201
    other = login(client, b).json()["token"]
    records = client.get("/api/v1/hogar", headers=bearer(other)).json()["records"]
    assert "write" in next(r for r in records if r["id"] == f"hijo-{tag}")["permissions"]

    assert client.get("/api/v1/sesion", headers=bearer(token)).json()["usuario"] == a
    assert client.delete("/api/v1/sesion", headers=bearer(token)).status_code == 204
    assert client.get("/api/v1/hogar", headers=bearer(token)).status_code == 401
    assert client.get("/api/v1/sesion", headers=bearer("inventado")).status_code == 401


def test_lockout_after_ten_failures(setup):
    client, clock = setup
    tag = uuid.uuid4().hex[:6]
    user = f"carla{tag}"
    setup_household(DSN, f"familia-{tag}", [(user, "Carla", CLAVE)])
    assert login(client, f"nadie{tag}").status_code == 401
    for _ in range(10):
        assert login(client, user, "equivocada").status_code == 401
    assert login(client, user).status_code == 429
    clock.now += timedelta(minutes=16)
    assert login(client, user).status_code == 200
    clock.now = datetime.now(UTC)
    with psycopg.connect(DSN) as conn:
        outcomes = [row[0] for row in conn.execute(
            "SELECT outcome FROM app_login_audit WHERE username = %s ORDER BY id", (user,)
        )]
    assert outcomes.count("bad_password") == 10 and "locked" in outcomes and outcomes[-1] == "ok"


def test_session_expires_after_twelve_hours(setup):
    client, clock = setup
    tag = uuid.uuid4().hex[:6]
    user = f"dani{tag}"
    setup_household(DSN, f"familia-{tag}", [(user, "Dani", CLAVE)])
    token = login(client, user).json()["token"]
    clock.now += timedelta(hours=12, minutes=1)
    assert client.get("/api/v1/sesion", headers=bearer(token)).status_code == 401
    clock.now = datetime.now(UTC)


def test_password_change_and_optional_totp(setup):
    client, clock = setup
    tag = uuid.uuid4().hex[:6]
    user = f"eli{tag}"
    setup_household(DSN, f"familia-{tag}", [(user, "Eli", CLAVE)])
    first = login(client, user).json()["token"]
    second = login(client, user).json()["token"]
    nueva = "otra clave bastante larga"
    assert client.post("/api/v1/sesion/clave", headers=bearer(first),
                       json={"actual": "mala", "nueva": nueva}).status_code == 403
    assert client.post("/api/v1/sesion/clave", headers=bearer(first),
                       json={"actual": CLAVE, "nueva": "corta"}).status_code == 422
    assert client.post("/api/v1/sesion/clave", headers=bearer(first),
                       json={"actual": CLAVE, "nueva": nueva}).status_code == 204
    assert client.get("/api/v1/sesion", headers=bearer(second)).status_code == 401
    assert login(client, user).status_code == 401

    setup_totp = client.post("/api/v1/sesion/totp", headers=bearer(first)).json()
    secret = setup_totp["secreto"]
    step = int(clock.now.timestamp()) // 30
    assert client.post("/api/v1/sesion/totp/confirmar", headers=bearer(first),
                       json={"codigo": "000000" if totp_code(secret, step) != "000000" else "111111"}).status_code == 400
    assert client.post("/api/v1/sesion/totp/confirmar", headers=bearer(first),
                       json={"codigo": totp_code(secret, step)}).status_code == 204

    assert login(client, user, nueva).json()["detail"] == "Falta el código de verificación"
    # El código usado al activar no sirve de nuevo; el siguiente sí.
    assert login(client, user, nueva, totp_code(secret, step)).status_code == 401
    clock.now += timedelta(seconds=30)
    ok = login(client, user, nueva, totp_code(secret, step + 1))
    assert ok.status_code == 200 and ok.json()["totp"] is True
    clock.now = datetime.now(UTC)
