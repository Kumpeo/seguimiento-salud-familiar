"""Alergias y vacunas con PostgreSQL: alta, lectura, anulación, exportación e informe.

Se ejecuta solo con SALUD_TEST_DSN apuntando a una base desechable.
"""

import os
import uuid
from functools import partial

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.clinical import clinical_router
from apps.api.cuentas import setup_household
from apps.api.migrate_records import migrate
from apps.api.record_maintenance import maintenance_router
from apps.api.record_repository import lookup_record
from apps.api.reports import ReportRequest, report_sections

DSN = os.environ.get("SALUD_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="Requiere SALUD_TEST_DSN con una base desechable")


@pytest.fixture(scope="module")
def household():
    migrate(DSN)
    tag = uuid.uuid4().hex[:6]
    subjects = setup_household(DSN, f"familia-{tag}", [
        (f"ana{tag}", "Ana", "clave de prueba larga"), (f"beto{tag}", "Beto", "clave de prueba larga"),
    ])
    ana, beto = subjects[f"ana{tag}"], subjects[f"beto{tag}"]
    app = FastAPI()
    identity = lambda token: token  # noqa: E731 - el token ficticio es el sujeto
    app.include_router(clinical_router(DSN, identity, partial(lookup_record, DSN)))
    app.include_router(maintenance_router(DSN, identity, partial(lookup_record, DSN)))
    return TestClient(app), ana, beto, f"adulto-ana{tag}"


def test_allergies_and_immunizations(household):
    client, ana, beto, record = household
    base = f"/api/v1/patients/{record}"

    def as_(subject):
        return {"Authorization": f"Bearer {subject}"}

    # Sin registros, el informe no afirma que no tenga alergias.
    with psycopg.connect(DSN) as conn:
        sections = dict(report_sections(conn, record, ReportRequest(kind="resumen")))
    assert sections["Alergias activas"] == ["No hay alergias registradas; esto no significa que no existan."]

    # Beto registra en el expediente de Ana (tiene todos los permisos sobre él).
    penicilina = client.post(f"{base}/allergies", headers=as_(beto), json={
        "substance": "Penicilina", "category": "medicamento", "reaction": "Ronchas", "severity": "grave",
    })
    assert penicilina.status_code == 201
    assert penicilina.json()["created_by"] == beto
    mani = client.post(f"{base}/allergies", headers=as_(ana), json={"substance": "Maní", "category": "alimento"})
    assert mani.status_code == 201
    assert client.post(f"{base}/allergies", headers=as_(ana), json={
        "substance": "x", "severity": "mortal",
    }).status_code == 422
    assert client.post(f"{base}/allergies", headers=as_("ajeno"), json={"substance": "x"}).status_code == 404

    vacuna = client.post(f"{base}/immunizations", headers=as_(ana), json={
        "vaccine": "Influenza", "dose": "anual", "administered_on": "2026-04-20", "source": "carnet",
    })
    assert vacuna.status_code == 201
    assert [row["vaccine"] for row in client.get(f"{base}/immunizations", headers=as_(beto)).json()] == ["Influenza"]

    # El informe pone primero las alergias activas, la grave antes.
    with psycopg.connect(DSN) as conn:
        sections = report_sections(conn, record, ReportRequest(kind="resumen"))
    assert sections[0][0] == "Alergias activas"
    assert sections[0][1][0].startswith("Penicilina (medicamento) · gravedad grave · reacción: Ronchas")
    assert any(title == "Vacunas registradas" and "Influenza" in lines[0] for title, lines in sections)

    # Anular el maní por error de ingreso: deja de aparecer, pero queda en la tabla completa.
    voided = client.post(f"/api/v1/expedientes/{record}/anulaciones", headers=as_(ana), json={
        "resource_type": "allergies", "resource_id": mani.json()["id"], "reason": "Ingresado por error",
    })
    assert voided.status_code == 201
    names = [row["substance"] for row in client.get(f"{base}/allergies", headers=as_(ana)).json()]
    assert names == ["Penicilina"]
    with psycopg.connect(DSN) as conn:
        assert conn.execute("SELECT void_reason FROM allergies_all WHERE id = %s",
                            (mani.json()["id"],)).fetchone() == ("Ingresado por error",)

    exported = client.get(f"/api/v1/expedientes/{record}/exportacion", headers=as_(ana)).json()
    assert [row["substance"] for row in exported["alergias"]] == ["Penicilina"]
    assert [row["vaccine"] for row in exported["vacunas"]] == ["Influenza"]


def test_declared_no_known_allergies(household):
    client, ana, _, _ = household
    tag = uuid.uuid4().hex[:6]
    subjects = setup_household(DSN, f"familia-{tag}", [(f"carla{tag}", "Carla", "clave de prueba larga")])
    record = f"adulto-carla{tag}"
    carla = subjects[f"carla{tag}"]
    assert client.post(f"/api/v1/patients/{record}/allergies", headers={"Authorization": f"Bearer {carla}"},
                       json={"substance": "Ninguna", "category": "ninguna_conocida"}).status_code == 201
    with psycopg.connect(DSN) as conn:
        sections = dict(report_sections(conn, record, ReportRequest(kind="completo")))
    assert sections["Alergias activas"] == ["Sin alergias conocidas (declaración registrada)."]
