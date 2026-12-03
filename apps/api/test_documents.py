from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from uuid import UUID
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import documents
from apps.api.access_policy import Patient
from apps.api.documents import document_router
from apps.api.records import RecordAccess


@pytest.mark.parametrize(
    ("token", "audit_fails", "status", "outcome"),
    [
        (None, False, 401, "unauthenticated"),
        ("otro", False, 404, "denied"),
        ("titular", False, 200, "allowed"),
        ("titular", True, 500, "allowed"),
    ],
)
def test_document_list_requires_permission_and_audit(monkeypatch, token, audit_fails, status, outcome):
    audit = Mock(side_effect=RuntimeError("Auditoría ficticia indisponible") if audit_fails else None)
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(documents.psycopg, "connect", Mock(return_value=connection))
    monkeypatch.setattr(documents, "insert_resource_audit", audit)
    list_rows = Mock(return_value=[{
        "id": "e1afa830-70e1-4eaa-af56-c437af6c516a",
        "sha256": "a" * 64,
        "mime": "application/pdf",
        "size_bytes": 20,
        "source": "ficticio",
        "document_date": date(2026, 1, 1),
        "verification": "documental",
    }])
    monkeypatch.setattr(documents, "list_documents", list_rows)

    app = FastAPI()
    patient = Patient("paciente-ficticio", "familia-ficticia", False, "titular")
    access = RecordAccess(patient.family_id, patient)
    app.include_router(document_router("ficticio", lambda value: value, lambda *_: access))
    client = TestClient(app, raise_server_exceptions=False)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = client.get(f"/api/v1/expedientes/{patient.id}/documentos?limit=2", headers=headers)

    assert response.status_code == status
    assert audit.call_args.kwargs["outcome"] == outcome
    assert audit.call_args.kwargs["resource_id"] is None
    if status == 200:
        list_rows.assert_called_once_with("ficticio", patient.id, limit=2)
        assert response.json()[0]["source"] == "ficticio"
        assert "storage_key" not in response.json()[0]
    else:
        list_rows.assert_not_called()


@pytest.mark.parametrize(("enabled", "token", "status"), [
    (False, "titular", 404),
    (True, None, 401),
    (True, "otro", 404),
    (True, "titular", 200),
])
def test_ocr_preview_requires_opt_in_and_document_access(monkeypatch, enabled, token, status):
    content = b"imagen ficticia"
    document_id = UUID("e1afa830-70e1-4eaa-af56-c437af6c516a")
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(documents.psycopg, "connect", Mock(return_value=connection))
    audit = Mock()
    monkeypatch.setattr(documents, "insert_resource_audit", audit)
    original = Mock(return_value=(str(document_id), "image/png", len(content), sha256(content).hexdigest()))
    monkeypatch.setattr(documents, "get_original", original)
    extract = Mock(return_value="Consulta ficticia")
    monkeypatch.setattr(documents, "extract_image_text", extract)
    storage = Mock(max_bytes=1024)
    storage.open_document.return_value = BytesIO(content)
    patient = Patient("paciente-ficticio", "familia-ficticia", False, "titular")
    access = RecordAccess(patient.family_id, patient)
    app = FastAPI()
    app.include_router(document_router(
        "ficticio", lambda value: value, lambda *_: access, storage=storage, enable_ocr=enabled,
    ))
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = TestClient(app).post(
        f"/api/v1/expedientes/{patient.id}/documentos/{document_id}/ocr/preview", headers=headers,
    )

    assert response.status_code == status
    if status == 200:
        extract.assert_called_once_with(content)
        assert audit.call_args.kwargs["resource_id"] == document_id
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json() == {
            "source_id": str(document_id), "status": "provisional", "text": "Consulta ficticia",
        }
    else:
        original.assert_not_called()
        extract.assert_not_called()


@pytest.mark.parametrize(("token", "exists", "status"), [
    ("otro", True, 404),
    ("titular", False, 404),
    ("titular", True, 201),
])
def test_ocr_review_uses_authorized_document_and_audits(monkeypatch, token, exists, status):
    document_id = UUID("e1afa830-70e1-4eaa-af56-c437af6c516a")
    reviewed_at = datetime(2026, 1, 1, tzinfo=UTC)
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connection.execute.return_value.fetchone.return_value = (reviewed_at,) if exists else None
    monkeypatch.setattr(documents.psycopg, "connect", Mock(return_value=connection))
    audit = Mock()
    monkeypatch.setattr(documents, "insert_resource_audit", audit)
    patient = Patient("paciente-ficticio", "familia-ficticia", False, "titular")
    access = RecordAccess(patient.family_id, patient)
    app = FastAPI()
    app.include_router(document_router("ficticio", lambda value: value, lambda *_: access, enable_ocr=True))

    response = TestClient(app).post(
        f"/api/v1/expedientes/{patient.id}/documentos/{document_id}/ocr/reviews",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": " Consulta ficticia corregida "},
    )

    assert response.status_code == status
    audit.assert_called_once()
    assert audit.call_args.args == (connection,)
    assert audit.call_args.kwargs["outcome"] == ("allowed" if status == 201 else "denied")
    if token == "otro":
        connection.execute.assert_not_called()
    else:
        assert connection.execute.call_args.args[1][1:] == (
            token, "Consulta ficticia corregida", document_id, patient.id,
        )
    if status == 201:
        assert response.json()["reviewed_at"] == reviewed_at.isoformat()
        assert response.json()["source_id"] == str(document_id)
        assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(("token", "has_review", "status"), [
    (None, True, 401),
    ("otro", True, 404),
    ("titular", False, 404),
    ("titular", True, 200),
])
def test_ocr_latest_review_requires_document_access(monkeypatch, token, has_review, status):
    document_id = UUID("e1afa830-70e1-4eaa-af56-c437af6c516a")
    review_id = UUID("80862c6b-4233-4831-8f24-b5bb68d85e9d")
    reviewed_at = datetime(2026, 1, 1, tzinfo=UTC)
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connection.execute.return_value.fetchone.return_value = (
        (review_id, reviewed_at, "Consulta ficticia") if has_review else None
    )
    monkeypatch.setattr(documents.psycopg, "connect", Mock(return_value=connection))
    audit = Mock()
    monkeypatch.setattr(documents, "insert_resource_audit", audit)
    patient = Patient("paciente-ficticio", "familia-ficticia", False, "titular")
    app = FastAPI()
    app.include_router(document_router(
        "ficticio", lambda value: value, lambda *_: RecordAccess(patient.family_id, patient),
        enable_ocr=True,
    ))

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = TestClient(app).get(
        f"/api/v1/expedientes/{patient.id}/documentos/{document_id}/ocr/reviews/latest", headers=headers,
    )

    assert response.status_code == status
    audit.assert_called_once()
    assert audit.call_args.kwargs["resource_id"] == (document_id if status == 200 else None)
    if token == "titular":
        assert connection.execute.call_args.args[1] == (patient.id, document_id)
    else:
        connection.execute.assert_not_called()
    if status == 200:
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json() == {
            "id": str(review_id), "source_id": str(document_id),
            "reviewed_at": reviewed_at.isoformat(), "text": "Consulta ficticia",
        }
