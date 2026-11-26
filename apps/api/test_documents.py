from datetime import date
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
