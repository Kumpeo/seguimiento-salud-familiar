from email.message import Message
from io import BytesIO
from urllib.error import HTTPError

import pytest

from infra import verificar_piloto_remoto as verificador

APP = "https://piloto.example"
ISSUER = "https://identidad.example/realms/piloto"


@pytest.mark.parametrize(
    ("status", "challenge", "expected"),
    [(401, "Bearer", True), (401, "Basic", False), (404, "", False), (302, "", False)],
)
def test_challenge_without_session(monkeypatch, status, challenge, expected):
    headers = Message()
    if challenge:
        headers["WWW-Authenticate"] = challenge

    class Opener:
        def open(self, url, *, timeout):
            raise HTTPError(url, status, "respuesta ficticia", headers, BytesIO())

    monkeypatch.setattr(verificador, "build_opener", lambda _: Opener())
    assert verificador.comprobar_ruta_protegida(APP) is expected


@pytest.mark.parametrize(
    ("issuer", "protected", "expected"),
    [(ISSUER, True, True), (APP, True, False), (ISSUER, False, False)],
)
def test_checks_require_exact_issuer_and_protected_route(issuer, protected, expected):
    payloads = {
        f"{APP}/api/v1/health": {"environment": "pilot"},
        f"{APP}/api/v1/ready": {"status": "ok"},
        f"{ISSUER}/.well-known/openid-configuration": {"issuer": issuer},
    }

    def check_route(url):
        assert url == f"{APP}/api/v1/expedientes/preflight-sintetico"
        return protected

    assert verificador.comprobar(APP, ISSUER, payloads.__getitem__, check_route) is expected
