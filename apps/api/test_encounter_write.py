from unittest.mock import MagicMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import encounters
from apps.api.access_policy import Patient
from apps.api.encounters import encounter_router
from apps.api.records import RecordAccess


@pytest.mark.parametrize(("token", "status"), [(None, 401), ("otro", 404), ("titular", 201)])
def test_create_encounter(monkeypatch, token, status):
    connection = MagicMock()
    transaction = connection.__enter__.return_value
    monkeypatch.setattr(encounters.psycopg, "connect", Mock(return_value=connection))
    insert = Mock()
    audit = Mock()
    monkeypatch.setattr(encounters, "insert_encounter", insert)
    monkeypatch.setattr(encounters, "insert_resource_audit", audit)
    patient = Patient("ficticio", "familia", False, "titular")
    app = FastAPI()
    app.include_router(encounter_router("ficticio", lambda value: value, lambda *_: RecordAccess("familia", patient)))
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = TestClient(app).post(
        "/api/v1/expedientes/ficticio/encuentros",
        headers=headers,
        json={"occurred_at": "2026-01-01T10:00:00Z", "specialty": "Ejemplo ficticio"},
    )
    assert response.status_code == status
    audit.assert_called_once()
    if status == 201:
        insert.assert_called_once()
        assert insert.call_args.args[0] is transaction
        assert audit.call_args.args[0] is transaction
        assert str(audit.call_args.kwargs["resource_id"]) == response.json()["id"]
    else:
        insert.assert_not_called()
