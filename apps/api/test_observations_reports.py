import re
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import observations, reports
from apps.api.access_policy import Patient
from apps.api.observation_repository import Observation
from apps.api.records import RecordAccess


@pytest.fixture
def api(monkeypatch):
    app = FastAPI()
    patient = Patient("fake-record", "fake-family", False, "owner")
    def lookup(*_):
        return RecordAccess(patient.family_id, patient)

    def authenticate(token):
        return token
    conn = MagicMock()
    monkeypatch.setattr(observations.psycopg, "connect", Mock(return_value=conn))
    observation_audit = Mock()
    report_audit = Mock()
    monkeypatch.setattr(observations, "insert_resource_audit", observation_audit)
    monkeypatch.setattr(reports, "insert_resource_audit", report_audit)
    app.include_router(observations.observation_router("synthetic", authenticate, lookup))
    app.include_router(reports.report_router("synthetic", authenticate, lookup))
    return TestClient(app, raise_server_exceptions=False), conn.__enter__.return_value, observation_audit, report_audit


def test_observation_transaction_and_validation(api, monkeypatch):
    client, transaction, audit, _ = api
    insert = Mock()
    monkeypatch.setattr(observations, "insert_observation", insert)
    payload = {"type": "magnitud ficticia", "unit": "u", "value": "1.25", "measured_at": "2026-01-01T10:00:00Z"}
    route = "/api/v1/expedientes/fake-record/observaciones"
    headers = {"Authorization": "Bearer owner"}
    result = client.post(route, json=payload, headers=headers)
    assert result.status_code == 201
    assert result.json()["value"] == "1.25"
    assert insert.call_args.args[0] is transaction
    assert audit.call_args.args[0] is transaction
    assert str(audit.call_args.kwargs["resource_id"]) == result.json()["id"]

    insert.reset_mock()
    assert client.post(route, json=payload).status_code == 401
    assert client.post(route, json=payload, headers={"Authorization": "Bearer other"}).status_code == 404
    assert client.post(route, json={**payload, "value": "NaN"}, headers=headers).status_code == 422
    assert client.post(route, json={**payload, "measured_at": "2026-01-01"}, headers=headers).status_code == 422
    insert.assert_not_called()


def test_dashboard_descriptive_values(api, monkeypatch):
    client, _, audit, _ = api
    row = Observation(uuid4(), "fake", Decimal("1.25"), "u", datetime(2026, 1, 1, tzinfo=UTC))
    fetch = Mock(return_value=[row])
    monkeypatch.setattr(observations, "list_observations", fetch)
    route = "/api/v1/expedientes/fake-record/dashboard"
    response = client.get(route, params={"type": "fake", "unit": "u"}, headers={"Authorization": "Bearer owner"})
    assert response.status_code == 200
    assert response.json()["average"] == "1.25"
    assert response.json()["count"] == 1
    fetch.assert_called_once_with("synthetic", "fake-record", type="fake", unit="u", limit=500)
    audit.assert_called_once()
    fetch.return_value = []
    response = client.get(route, params={"type": "fake", "unit": "missing"}, headers={"Authorization": "Bearer owner"})
    assert response.json()["average"] is None


@pytest.mark.parametrize("kind", ["resumen", "especialidad", "completo"])
def test_report_is_pdf_and_audited(api, monkeypatch, kind):
    client, transaction, _, audit = api
    sections = Mock(return_value=[("Ejemplo", ["Ficticio & <sin registro>"])])
    monkeypatch.setattr(reports, "report_sections", sections)
    payload = {"kind": kind}
    if kind == "especialidad":
        payload["specialty"] = "Área ficticia"
    route = "/api/v1/expedientes/fake-record/informes"
    assert client.post(route, json=payload).status_code == 401
    assert client.post(route, json=payload, headers={"Authorization": "Bearer other"}).status_code == 404
    sections.assert_not_called()
    response = client.post(route, json=payload, headers={"Authorization": "Bearer owner"})
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert "attachment;" in response.headers["content-disposition"]
    assert audit.call_args.args[0] is transaction
    assert audit.call_args.kwargs["resource_type"] == "report"
    sections.assert_called_once()


def test_report_fails_closed_if_audit_fails(api, monkeypatch):
    client, _, _, audit = api
    monkeypatch.setattr(reports, "report_sections", Mock(return_value=[]))
    audit.side_effect = RuntimeError("Audit unavailable")
    response = client.post(
        "/api/v1/expedientes/fake-record/informes",
        json={"kind": "resumen"}, headers={"Authorization": "Bearer owner"},
    )
    assert response.status_code == 500
    assert not response.content.startswith(b"%PDF")


def test_summary_keeps_one_page():
    payload = reports.ReportRequest(kind="resumen")
    rows = [("Ejemplo", [f"Dato ficticio {i}: " + "texto " * 200 for i in range(200)])]
    pdf = reports.render_report("fake-patient", payload, rows, datetime.now(UTC))
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 1


def test_specialty_selection_requires_specialty_kind():
    with pytest.raises(ValueError):
        reports.ReportRequest(kind="completo", observation_types=["ficticio"])
