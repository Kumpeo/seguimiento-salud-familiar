from hashlib import sha256
from unittest.mock import MagicMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import documents
from apps.api.access_policy import Patient
from apps.api.document_storage import PrivateDocumentStorage
from apps.api.document_validation import DocumentValidationUnavailable, validate_document
from apps.api.documents import document_router
from apps.api.records import RecordAccess

BODY = b"documento ficticio para ensayo"
BASE = "/api/v1/expedientes/ficticio/documentos"
HEADERS = {
    "Authorization": "Bearer titular",
    "Content-Type": "application/pdf",
    "X-Document-Source": "manual",
}


@pytest.fixture
def services(monkeypatch, tmp_path):
    connection = MagicMock()
    monkeypatch.setattr(documents.psycopg, "connect", Mock(return_value=connection))
    insert = Mock()
    audit = Mock()
    find = Mock()
    validate = Mock(return_value=True)
    monkeypatch.setattr(documents, "insert_document", insert)
    monkeypatch.setattr(documents, "insert_resource_audit", audit)
    monkeypatch.setattr(documents, "get_original", find)
    patient = Patient("ficticio", "familia", False, "titular")
    app = FastAPI()
    authenticate = Mock(side_effect=lambda value: value)
    app.include_router(document_router(
        "ficticio", authenticate, lambda *_: RecordAccess("familia", patient),
        storage=PrivateDocumentStorage(tmp_path, max_bytes=100), validator=validate,
    ))
    client = TestClient(app, raise_server_exceptions=False)
    client.test_authenticate = authenticate
    return client, insert, audit, find, validate


def test_original_roundtrip(services, tmp_path):
    client, insert, audit, find, validate = services
    response = client.post(BASE, headers=HEADERS, content=BODY)
    assert response.status_code == 201
    metadata = response.json()
    assert metadata["sha256"] == sha256(BODY).hexdigest()
    assert metadata["size_bytes"] == len(BODY)
    assert "storage_key" not in metadata
    key = insert.call_args.args[2]
    assert audit.call_args.args[0] is insert.call_args.args[0]
    assert validate.call_count == 1
    find.return_value = (key, "application/pdf", len(BODY), sha256(BODY).hexdigest())
    url = BASE + "/" + metadata["id"] + "/descarga"
    downloaded = client.get(url, headers=HEADERS)
    assert downloaded.status_code == 200
    assert downloaded.content == BODY
    assert downloaded.headers["cache-control"] == "no-store"
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert audit.call_args.kwargs["resource_id"] == insert.call_args.args[3].id
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize(("token", "status"), [("otro", 404), (None, 401)])
def test_transfer_without_permission(services, token, status):
    client, insert, audit, find, validate = services
    headers = dict(HEADERS)
    if token is None:
        headers.pop("Authorization")
    else:
        headers["Authorization"] = f"Bearer {token}"
    assert client.post(BASE, headers=headers, content=BODY).status_code == status
    url = BASE + "/12345678-1234-1234-1234-123456789abc/descarga"
    assert client.get(url, headers=headers).status_code == status
    insert.assert_not_called()
    find.assert_not_called()
    validate.assert_not_called()
    assert audit.call_count == 2


def test_upload_rejected_or_unavailable(services, tmp_path):
    client, insert, _, _, validate = services
    assert client.post(BASE, headers=HEADERS, content=b"a" * 101).status_code == 413
    validate.return_value = False
    assert client.post(BASE, headers=HEADERS, content=BODY).status_code == 400
    validate.side_effect = DocumentValidationUnavailable("indisponible")
    assert client.post(BASE, headers=HEADERS, content=BODY).status_code == 503
    insert.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_failed_audit_removes_original(services, tmp_path):
    client, _, audit, _, _ = services
    audit.side_effect = RuntimeError("fallo ficticio")
    assert client.post(BASE, headers=HEADERS, content=BODY).status_code == 500
    assert not list(tmp_path.iterdir())


def test_failed_commit_removes_original(services, tmp_path):
    client, insert, audit, find, _ = services
    connection = documents.psycopg.connect.return_value
    connection.__exit__.side_effect = RuntimeError("fallo ficticio al confirmar")

    assert client.post(BASE, headers=HEADERS, content=BODY).status_code == 500
    insert.assert_called_once()
    audit.assert_called_once()
    assert insert.call_args.args[0] is audit.call_args.args[0]
    connection.__exit__.assert_called_once_with(None, None, None)
    assert not list(tmp_path.iterdir())

    connection.__exit__.side_effect = None
    retried = client.post(BASE, headers=HEADERS, content=BODY)
    assert retried.status_code == 201
    assert [path.read_bytes() for path in tmp_path.iterdir()] == [BODY]

    key = insert.call_args.args[2]
    find.return_value = (key, "application/pdf", len(BODY), sha256(BODY).hexdigest())
    downloaded = client.get(f"{BASE}/{retried.json()['id']}/descarga", headers=HEADERS)
    assert downloaded.status_code == 200
    assert downloaded.content == BODY


PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


@pytest.mark.parametrize("content, mime, expected", [
    (PDF, "application/pdf", True),
    (PDF, "image/png", False),
    (BODY, "application/pdf", False),
    (PDF.replace(b"/Catalog", b"/Catalog /OpenAction 2 0 R"), "application/pdf", False),
    (PDF.replace(b"/Catalog", b"/Catalog /J#61vaScript (x)"), "application/pdf", False),
    (PDF.replace(b"%%EOF", b""), "application/pdf", False),
    (b"\xff\xd8\xff\xe0ficticio\xff\xd9", "image/jpeg", True),
    (b"\xff\xd8\xff\xe0truncado", "image/jpeg", False),
    (b"\x89PNG\r\n\x1a\nficticioIEND\xaeB`\x82", "image/png", True),
    (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00", "image/heic", True),
    (b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00", "image/heic", False),
    (PDF, "text/html", False),
])
def test_validation_checks_real_content(content, mime, expected):
    from io import BytesIO

    assert validate_document(BytesIO(content), mime) is expected


def test_credential_revoked_during_scan(services, tmp_path):
    client, insert, _, _, _ = services
    client.test_authenticate.side_effect = ["titular", None]
    assert client.post(BASE, headers=HEADERS, content=BODY).status_code == 401
    insert.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_original_integrity_failure_never_returns_bytes(services):
    client, insert, _, find, _ = services
    response = client.post(BASE, headers=HEADERS, content=BODY)
    assert response.status_code == 201
    key = insert.call_args.args[2]
    find.return_value = (key, "application/pdf", len(BODY), "0" * 64)
    url = BASE + "/" + response.json()["id"] + "/descarga"
    downloaded = client.get(url, headers=HEADERS)
    assert downloaded.status_code == 503
    assert BODY not in downloaded.content
