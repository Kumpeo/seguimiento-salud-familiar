from argparse import ArgumentTypeError
from email.message import Message
from http.client import IncompleteRead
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
    ("issuer", "protected", "health", "expected"),
    [
        (ISSUER, True, {"environment": "pilot", "status": "ok"}, True),
        (APP, True, {"environment": "pilot", "status": "ok"}, False),
        (ISSUER, False, {"environment": "pilot", "status": "ok"}, False),
        (ISSUER, True, {"environment": "pilot", "status": "unavailable"}, False),
        (ISSUER, True, {"environment": "pilot"}, False),
        (ISSUER, True, {"environment": "local", "status": "ok"}, False),
    ],
)
def test_checks_require_exact_issuer_and_protected_route(issuer, protected, health, expected):
    payloads = {
        f"{APP}/api/v1/health": health,
        f"{APP}/api/v1/ready": {"status": "ok"},
        f"{ISSUER}/.well-known/openid-configuration": {"issuer": issuer},
    }

    def check_route(url):
        assert url == f"{APP}/api/v1/expedientes/preflight-sintetico"
        return protected

    assert verificador.comprobar(APP, ISSUER, payloads.__getitem__, check_route) is expected


def test_incomplete_response_keeps_other_checks_running(capsys):
    def read(url):
        if url.endswith("/health"):
            raise IncompleteRead(b"")
        return {"status": "ok", "issuer": ISSUER}

    assert not verificador.comprobar(APP, ISSUER, read, lambda _: True)
    output = capsys.readouterr().out
    assert "API: FALLÓ" in output
    assert "Base configurada: OK" in output
    assert "Ruta de expedientes sin sesión: OK" in output


def test_incomplete_protected_response_is_a_failed_check(monkeypatch):
    class Opener:
        def open(self, url, *, timeout):
            raise IncompleteRead(b"")

    monkeypatch.setattr(verificador, "build_opener", lambda _: Opener())
    assert not verificador.comprobar_ruta_protegida(APP)


@pytest.mark.parametrize(
    "value",
    [
        "https://[::1",
        "https://piloto.example:abc",
        "https://piloto.example:65536",
        "https://piloto.example:0",
        "https://piloto .example",
        "https://piloto.example?",
        "https://piloto.example#",
    ],
)
def test_invalid_https_url_is_an_argument_error(value):
    with pytest.raises(ArgumentTypeError):
        verificador.url_https(value)


def test_https_url_preserves_port_and_realm():
    assert verificador.url_https("https://piloto.example:8443/realms/piloto/") == "https://piloto.example:8443/realms/piloto"


def test_successful_http_response_does_not_prove_route_is_protected(monkeypatch):
    class Opener:
        def open(self, url, *, timeout):
            return BytesIO(b"<html>demo ficticia</html>")

    monkeypatch.setattr(verificador, "build_opener", lambda _: Opener())
    assert not verificador.comprobar_ruta_protegida(APP)
