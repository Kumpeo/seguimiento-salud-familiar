from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health_contract():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "environment": "local"}


def test_patient_routes_are_absent_at_bootstrap():
    assert client.get("/api/v1/patients").status_code == 404


def test_only_expected_hosts_are_accepted():
    response = client.get("/api/v1/health", headers={"Host": "example.org"})
    assert response.status_code == 400
