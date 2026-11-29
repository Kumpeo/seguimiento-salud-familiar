"""Ensayo con identidad OIDC y PostgreSQL reales de CI, exclusivamente ficticio."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from os import environ
from pathlib import Path
from subprocess import CompletedProcess, check_output, run
from unittest.mock import patch

import psycopg
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from psycopg import sql
from reportlab.pdfgen import canvas

from apps.api.main import create_pilot_app
from apps.api.snapshot_backup import capture_snapshot, restore_documents
from apps.api.synthetic_backup import decrypt_backup, encrypt_backup


def checked(response, status):
    assert response.status_code == status, f"Se esperaba {status}; llegó {response.status_code}"
    if status == 204:
        assert not response.content
        return response
    return response.json() if response.headers.get("content-type", "").startswith("application/json") else response


def fixture_scanner(args, **kwargs):
    # El antivirus se sustituye únicamente en el ensayo integrado: libmagic sigue real.
    if args[0] == "clamscan":
        return CompletedProcess(args, 0, b"", b"")
    return run(args, **kwargs)


def check_clinical(dsn, first, second):
    a = {"Authorization": f"Bearer {first[1]}"}
    b = {"Authorization": f"Bearer {second[1]}"}
    patient = "0-sin-permiso"
    base = f"/api/v1/expedientes/{patient}"
    clinical = f"/api/v1/patients/{patient}"
    when = "2026-01-01T12:00:00Z"

    directory = environ["SALUD_DOCUMENT_STORAGE_DIR"]
    with patch.dict(environ, {
        "SALUD_SYNTHETIC_MEDICAL_SHARES": "1",
    }), patch("apps.api.document_validation.run", side_effect=fixture_scanner):
        with TestClient(create_pilot_app()) as client:
            encounter = checked(client.post(
                base + "/encuentros", headers=a,
                json={"occurred_at": when, "specialty": "Especialidad ficticia", "notes": "Nota ficticia"},
            ), 201)
            rows = checked(client.get(base + "/encuentros", headers=a), 200)
            assert encounter["id"] in {row["id"] for row in rows}

            pdf = BytesIO()
            page = canvas.Canvas(pdf)
            page.drawString(40, 40, "Documento ficticio de prueba")
            page.save()
            original = pdf.getvalue()
            document = checked(client.post(base + "/documentos", headers={
                **a, "Content-Type": "application/pdf", "X-Document-Source": "ficticio",
            }, content=original), 201)
            assert document["sha256"] == sha256(original).hexdigest()
            assert "storage_key" not in document
            downloaded = checked(client.get(base + f"/documentos/{document['id']}/descarga", headers=a), 200)
            assert downloaded.content == original
            assert downloaded.headers["Cache-Control"] == "no-store"

            order = checked(client.post(clinical + "/exam-orders", headers=a, json={
                "ordered_at": when, "status": "solicitado", "encounter_id": encounter["id"],
            }), 201)
            assert checked(client.get(clinical + "/exam-results", headers=a), 200) == []
            result = checked(client.post(clinical + "/exam-results", headers=a, json={
                "analyte": "Variable ficticia", "source_type": "documental", "document_id": document["id"],
                "value": "3.5", "unit": "unidad ficticia",
            }), 201)
            link = checked(client.post(clinical + "/exam-links", headers=a, json={
                "order_id": order["id"], "result_id": result["id"],
            }), 201)
            checked(client.delete(clinical + f"/exam-links/{link['id']}", headers=a), 204)
            assert checked(client.get(clinical + "/exam-orders", headers=a), 200)[0]["status"] == "solicitado"
            assert checked(client.get(clinical + "/exam-results", headers=a), 200)[0]["id"] == result["id"]

            medication = checked(client.post(clinical + "/medication-orders", headers=a, json={
                "drug": "Producto ficticio", "source": "declarado",
            }), 201)
            assert checked(client.get(clinical + "/medication-uses", headers=a), 200) == []
            checked(client.post(clinical + "/medication-acquisitions", headers=a, json={
                "medication_order_id": medication["id"], "status": "adquirido",
            }), 201)
            assert checked(client.get(clinical + "/medication-uses", headers=a), 200) == []
            use = checked(client.post(clinical + "/medication-uses", headers=a, json={
                "medication_order_id": medication["id"], "state": "no_consumido",
            }), 201)
            assert use["state"] == "no_consumido"

            for value in ("10", "20"):
                checked(client.post(base + "/observaciones", headers=a, json={
                    "type": "serie-ficticia", "value": value, "unit": "unidad", "measured_at": when,
                    "source_id": document["id"],
                }), 201)
            series = checked(client.get(base + "/dashboard", headers=a, params={
                "type": "serie-ficticia", "unit": "unidad",
            }), 200)
            assert series["count"] == 2 and Decimal(series["average"]) == Decimal("15")
            for body in (
                {"kind": "resumen"},
                {"kind": "especialidad", "specialty": "Especialidad ficticia"},
                {"kind": "completo"},
            ):
                report = checked(client.post(base + "/informes", headers=a, json=body), 200)
                assert report.content.startswith(b"%PDF-")
                assert report.headers["cache-control"] == "no-store"

            share = checked(client.post(base + "/shares", headers=a, json={
                "recipient_email": "adulto-b@example.invalid",
                "expires_at": (datetime.now(UTC) + timedelta(minutes=15)).isoformat(),
                "encounter_ids": [encounter["id"]],
            }), 201)
            shared = f"/api/v1/shares/{share['id']}"
            assert checked(client.post(shared + "/activate", headers=b), 200)["state"] == "active"
            assert checked(client.get(shared + "/encounters", headers=b), 200)[0]["id"] == encounter["id"]
            assert checked(client.post(base + f"/shares/{share['id']}/revoke", headers=a), 200)["state"] == "revoked"
            checked(client.get(shared + "/encounters", headers=b), 404)

        with psycopg.connect(dsn) as conn:
            assert conn.execute(
                "SELECT count(*) FROM resource_audit WHERE record_id = %s AND outcome = 'allowed'", (patient,),
            ).fetchone()[0] >= 15
            assert conn.execute(
                "SELECT count(*) FROM medical_share_audit WHERE patient_id = %s AND outcome = 'allowed'", (patient,),
            ).fetchone()[0] == 4
            storage_key = conn.execute(
                "SELECT storage_key FROM documents WHERE id = %s", (document["id"],),
            ).fetchone()[0]
            assert (Path(directory) / storage_key).read_bytes() == original
        check_restoration(dsn, Path(directory))
    print("Flujos de encuentros, documentos, exámenes independientes, medicamentos, mediciones, PDFs y revocación verificados.")

def check_restoration(dsn, directory):
    container = environ["SALUD_CI_CONTAINER"]
    def dump(snapshot):
        return check_output([
            "docker", "exec", container, "pg_dump", "-U", "salud_ci",
            "-Fc", "--snapshot", snapshot, "salud_ci",
        ])

    snapshot = capture_snapshot(dsn, directory, dump)
    key = Fernet.generate_key()
    restored = decrypt_backup(encrypt_backup(snapshot, key), key)
    run(["docker", "exec", container, "createdb", "-U", "salud_ci", "salud_integrated_restore"], check=True)
    run([
        "docker", "exec", "-i", container, "pg_restore", "-U", "salud_ci",
        "-d", "salud_integrated_restore", "--exit-on-error", "--single-transaction",
    ], input=restored.database_dump, check=True)
    with psycopg.connect(dsn) as source, psycopg.connect(dsn, dbname="salud_integrated_restore") as target:
        for table in (
            "records", "encounters", "documents", "exam_orders", "exam_results", "order_result_links",
            "medication_orders", "medication_acquisitions", "medication_uses", "observations",
            "resource_audit", "medical_shares", "medical_share_audit",
        ):
            query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            assert source.execute(query).fetchone() == target.execute(query).fetchone()
        assert target.execute("SELECT state FROM medication_uses").fetchone() == ("no_consumido",)
        assert target.execute("SELECT revoked_at IS NOT NULL FROM medical_shares").fetchone() == (True,)
        restore_documents(target, restored, directory / "restored")
        assert len(restored.documents) == 1
    print("Respaldo y restauración de datos clínicos integrados y originales verificados.")
