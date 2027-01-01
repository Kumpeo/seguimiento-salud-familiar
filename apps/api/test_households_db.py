"""Prueba de integración con PostgreSQL: hogar, permisos, anulación, auditoría y exportación.

Se ejecuta solo con SALUD_TEST_DSN apuntando a una base desechable.
"""

import os
import uuid
from datetime import UTC, date, datetime
from functools import partial

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.encounters import encounter_router
from apps.api.households import adulthood, household_router
from apps.api.migrate_records import migrate
from apps.api.record_maintenance import maintenance_router
from apps.api.record_repository import audit_record_read, lookup_record
from apps.api.records import record_router

DSN = os.environ.get("SALUD_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="Requiere SALUD_TEST_DSN con una base desechable")


@pytest.fixture(scope="module")
def client():
    migrate(DSN)
    app = FastAPI()
    identity = lambda token: token  # noqa: E731 - el token ficticio es el sujeto
    app.include_router(record_router(identity, partial(lookup_record, DSN), partial(audit_record_read, DSN)))
    app.include_router(encounter_router(DSN, identity, partial(lookup_record, DSN)))
    app.include_router(household_router(DSN, identity))
    app.include_router(maintenance_router(DSN, identity, partial(lookup_record, DSN)))
    return TestClient(app)


def bootstrap(dsn, family, admin, name, record):
    """Alta mínima del hogar con un adulto administrador (equivale a `cuentas hogar` sin contraseña)."""
    with psycopg.connect(dsn) as conn:
        if conn.execute("SELECT 1 FROM record_families WHERE id = %s", (family,)).fetchone():
            raise ValueError("El hogar ya existe")
        conn.execute("INSERT INTO record_families VALUES (%s)", (family,))
        conn.execute("INSERT INTO record_accounts VALUES (%s)", (admin,))
        conn.execute(
            "INSERT INTO record_memberships (family_id, account_id, role, display_name) VALUES (%s, %s, 'admin', %s)",
            (family, admin, name),
        )
        conn.execute(
            "INSERT INTO records (id, family_id, is_minor, owner_id, display_name) VALUES (%s, %s, false, %s, %s)",
            (record, family, admin, name),
        )


def as_(subject):
    return {"Authorization": f"Bearer {subject}"}


def test_household_lifecycle(client):
    tag = uuid.uuid4().hex[:8]
    admin, other, outsider = f"admin-{tag}", f"otro-{tag}", f"ajeno-{tag}"
    adult_a, adult_b, minor = f"adulto-a-{tag}", f"adulto-b-{tag}", f"menor-{tag}"
    bootstrap(DSN, f"familia-{tag}", admin, "Adulto A ficticio", adult_a)
    with pytest.raises(ValueError):
        bootstrap(DSN, f"familia-{tag}", admin, "Adulto A ficticio", adult_a)

    view = client.get("/api/v1/hogar", headers=as_(admin)).json()
    assert view["role"] == "admin"
    assert [r["id"] for r in view["records"]] == [adult_a]
    assert set(view["records"][0]["permissions"]) == {"read", "write", "document", "report", "share", "audit"}
    assert client.get("/api/v1/hogar", headers=as_(outsider)).status_code == 404
    assert client.get("/api/v1/hogar").status_code == 401

    member = {"oidc_subject": other, "display_name": "Adulto B ficticio"}
    assert client.post("/api/v1/hogar/miembros", headers=as_(admin), json=member).status_code == 201
    assert client.post("/api/v1/hogar/miembros", headers=as_(admin), json=member).status_code == 409
    assert client.post("/api/v1/hogar/miembros", headers=as_(other),
                       json={"oidc_subject": outsider, "display_name": "X"}).status_code == 403
    assert client.get("/api/v1/hogar", headers=as_(other)).json()["records"] == []

    created = client.post("/api/v1/hogar/expedientes", headers=as_(admin), json={
        "id": adult_b, "display_name": "Adulto B ficticio", "is_minor": False, "owner_subject": other,
    })
    assert created.status_code == 201
    assert client.post("/api/v1/hogar/expedientes", headers=as_(other), json={
        "id": f"x-{tag}", "display_name": "X", "is_minor": True, "birth_date": "2015-01-01",
    }).status_code == 403
    assert client.post("/api/v1/hogar/expedientes", headers=as_(admin), json={
        "id": f"viejo-{tag}", "display_name": "X", "is_minor": True, "birth_date": "2000-01-01",
    }).status_code == 422
    born = date(2015, 2, 28)
    minor_view = client.post("/api/v1/hogar/expedientes", headers=as_(admin), json={
        "id": minor, "display_name": "Menor ficticio", "is_minor": True, "birth_date": born.isoformat(),
    })
    assert minor_view.status_code == 201

    # Representación para el otro adulto: vence al cumplir 18 años.
    granted = client.post("/api/v1/hogar/permisos", headers=as_(admin), json={
        "record_id": minor, "account_subject": other, "scopes": ["read", "write"],
        "expires_at": "2099-01-01T00:00:00Z",
    })
    assert granted.status_code == 201
    assert {datetime.fromisoformat(g["expires_at"]) for g in granted.json()} == {adulthood(born)}

    # El titular adulto decide qué delega de su expediente, incluida la escritura.
    assert client.post("/api/v1/hogar/permisos", headers=as_(other), json={
        "record_id": adult_b, "account_subject": admin, "scopes": ["read", "write"],
    }).status_code == 201
    assert client.post("/api/v1/hogar/permisos", headers=as_(admin), json={
        "record_id": adult_b, "account_subject": admin, "scopes": ["read"],
    }).status_code == 403
    assert client.get(f"/api/v1/expedientes/{adult_b}", headers=as_(admin)).status_code == 200
    assert client.get(f"/api/v1/expedientes/{adult_a}", headers=as_(other)).status_code == 404

    # Registro y anulación por el representante.
    url = f"/api/v1/expedientes/{minor}/encuentros"
    first = client.post(url, headers=as_(other), json={"occurred_at": "2026-01-01T10:00:00Z", "notes": "Error"})
    second = client.post(url, headers=as_(other), json={"occurred_at": "2026-01-01T10:00:00Z", "notes": "Correcto"})
    assert first.status_code == second.status_code == 201
    voids = f"/api/v1/expedientes/{minor}/anulaciones"
    body = {"resource_type": "encounters", "resource_id": first.json()["id"], "reason": "Dato mal ingresado"}
    assert client.post(voids, headers=as_(other), json={**body, "replaced_by": first.json()["id"]}).status_code == 422
    assert client.post(voids, headers=as_(outsider), json=body).status_code == 404
    voided = client.post(voids, headers=as_(other), json={**body, "replaced_by": second.json()["id"]})
    assert voided.status_code == 201
    assert client.post(voids, headers=as_(other), json=body).status_code == 404
    listed = client.get(url, headers=as_(other)).json()
    assert [e["id"] for e in listed] == [second.json()["id"]]
    with psycopg.connect(DSN) as conn:
        assert conn.execute(
            "SELECT void_reason, replaced_by::text FROM encounters_all WHERE id = %s", (first.json()["id"],)
        ).fetchone() == ("Dato mal ingresado", second.json()["id"])

    # Auditoría: el representante sin facultad de auditoría no la ve; el administrador sí.
    assert client.get(f"/api/v1/expedientes/{minor}/auditoria", headers=as_(other)).status_code == 404
    events = client.get(f"/api/v1/expedientes/{minor}/auditoria", headers=as_(admin)).json()
    assert any(e["action"] == "void" and e["actor"] == "Adulto B ficticio" for e in events)
    assert any(e["action"] == "crear encounter" for e in events)

    # Exportación: solo registros vigentes, sin claves de almacenamiento.
    exported = client.get(f"/api/v1/expedientes/{minor}/exportacion", headers=as_(admin))
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    data = exported.json()
    assert [e["id"] for e in data["encuentros"]] == [second.json()["id"]]
    assert "storage_key" not in exported.text
    assert client.get(f"/api/v1/expedientes/{minor}/exportacion", headers=as_(other)).status_code == 404

    # Revocación inmediata.
    revoked = client.post("/api/v1/hogar/permisos/revocar", headers=as_(admin),
                          json={"record_id": minor, "account_subject": other})
    assert revoked.status_code == 200 and len(revoked.json()) == 2
    assert client.get(url, headers=as_(other)).status_code == 404
    assert minor not in [r["id"] for r in client.get("/api/v1/hogar", headers=as_(other)).json()["records"]]
    assert datetime.now(UTC) < adulthood(born)
