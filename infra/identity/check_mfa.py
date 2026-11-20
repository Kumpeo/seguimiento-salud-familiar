"""Ejercita el flujo OIDC y TOTP únicamente contra el Keycloak local de CI."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from apps.api.access_policy import Action, Grant, Patient, allows
from apps.api.main import app
from apps.api.records import RecordAccess, record_router

ISSUER = "http://127.0.0.1:8080/realms/salud-familiar-piloto"
CALLBACK = "http://127.0.0.1:5173/"


def totp(secret):
    key = "".join(secret.split()).upper()
    raw = base64.b32decode(key + "=" * (-len(key) % 8))
    if time.time() % 30 > 26:
        time.sleep(5)
    step = int(time.time()) // 30
    digest = hmac.digest(raw, step.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 15
    return f"{(int.from_bytes(digest[offset:offset + 4], 'big') & 0x7fffffff) % 1000000:06d}", step


def start(page, name, password):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    state = secrets.token_urlsafe(24)
    page.goto(ISSUER + "/protocol/openid-connect/auth?" + urlencode({
        "client_id": "salud-familiar-web",
        "redirect_uri": CALLBACK,
        "response_type": "code",
        "scope": "openid profile",
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
    }))
    page.locator("#username").fill(name)
    page.locator("#password").fill(password)
    page.locator("#kc-login").click()
    return state, verifier


def check_callback(page, state):
    page.wait_for_url(lambda url: url.startswith(CALLBACK + "?"))
    query = parse_qs(urlparse(page.url).query)
    assert query.get("state") == [state] and "code" in query and "error" not in query
    return query["code"][0]


def check_user(browser, name):
    initial = os.environ["SALUD_CI_INITIAL_PASSWORD"]
    final = secrets.token_urlsafe(32)
    with browser.new_context() as ctx:
        page = ctx.new_page()
        state, _ = start(page, name, initial)
        secret = None
        changed = False
        for _ in range(2):
            try:
                page.locator("#password-new, #totp").first.wait_for(timeout=12000)
            except Exception:
                controls = page.locator("input, button, a[id]").evaluate_all(
                    "(nodes) => nodes.map(n => n.id).filter(Boolean)"
                )
                raise RuntimeError(f"Controles de la pantalla de inscripción: {controls}") from None
            if page.locator("#password-new").is_visible():
                page.locator("#password-new").fill(final)
                page.locator("#password-confirm").fill(final)
                page.locator("form button[type=submit], form input[type=submit]").first.click()
                changed = True
            else:
                manual = page.locator('a[href*="mode=manual"], a#mode-manual').first
                if manual.is_visible():
                    manual.click()
                secret = page.locator("#kc-totp-secret-key").inner_text()
                code, step = totp(secret)
                page.locator("#totp").fill(code)
                page.locator("#userLabel").fill("Autenticador de prueba")
                page.locator("form button[type=submit], form input[type=submit]").first.click()
        assert changed and secret
        check_callback(page, state)

    with browser.new_context() as ctx:
        page = ctx.new_page()
        state, verifier = start(page, name, final)
        challenge = page.locator("#otp")
        expect(challenge).to_be_visible()
        while int(time.time()) // 30 <= step:
            time.sleep(1)
        code, _ = totp(secret)
        challenge.fill(code)
        page.locator("#kc-login").click()
        code = check_callback(page, state)
        token = exchange_token(code, verifier)
        identity = userinfo(token)
        assert identity and identity.get("preferred_username") == name
        subject = identity.get("sub")
        assert isinstance(subject, str) and subject
    print(f"{name}: inscripción y segundo factor verificados")
    return subject, token


def exchange_token(code, verifier):
    endpoint = ISSUER + "/protocol/openid-connect"
    form = urlencode({
        "grant_type": "authorization_code",
        "client_id": "salud-familiar-web",
        "redirect_uri": CALLBACK,
        "code": code,
        "code_verifier": verifier,
    }).encode()
    with urlopen(Request(endpoint + "/token", data=form), timeout=10) as response:
        return json.load(response)["access_token"]


def userinfo(token):
    endpoint = ISSUER + "/protocol/openid-connect/userinfo"
    response = httpx.get(endpoint, headers={"Authorization": "Bearer " + token}, timeout=10)
    if response.status_code in (401, 403):
        return None
    response.raise_for_status()
    return response.json()


def authenticate(token):
    identity = userinfo(token)
    subject = identity.get("sub") if identity else None
    return subject if isinstance(subject, str) and subject else None


def check_record_permissions(owner, other):
    assert owner != other, "Las cuentas deben tener sujetos OIDC distintos"
    family = "familia-ci"
    patient = Patient("expediente-ci", family, False, owner)
    now = datetime.now(timezone.utc)
    grant = Grant(other, patient.id, frozenset({Action.READ}), now, now + timedelta(minutes=5))
    assert allows(owner, family, patient, Action.WRITE, (), now)
    assert not allows(other, family, patient, Action.READ, (), now)
    assert allows(other, family, patient, Action.READ, (grant,), now)
    assert not allows(other, family, patient, Action.WRITE, (grant,), now)
    assert not allows(other, "otra-familia-ci", patient, Action.READ, (grant,), now)
    return patient, grant


def check_api_permissions(first, second):
    records = {}
    for owner, other in ((first, second), (second, first)):
        patient, grant = check_record_permissions(owner[0], other[0])
        for case, family, grants in (
            ("sin-permiso", patient.family_id, ()),
            ("delegado", patient.family_id, (grant,)),
            ("otra-familia", "otra-familia-ci", (grant,)),
        ):
            path_id = f"{len(records)}-{case}"
            record = Patient(path_id, patient.family_id, patient.is_minor, patient.owner_id)
            scoped_grants = tuple(
                Grant(g.account_id, path_id, g.scopes, g.starts_at, g.expires_at) for g in grants
            )
            records[path_id] = (record, scoped_grants, other[0], family)

    def lookup(subject, patient_id):
        if patient_id not in records or subject not in (first[0], second[0]):
            return None
        patient, grants, delegate, family = records[patient_id]
        return RecordAccess(family if subject == delegate else patient.family_id, patient, grants)

    app.include_router(record_router(authenticate, lookup))
    tokens = {first[0]: first[1], second[0]: second[1]}
    with TestClient(app) as client:
        for patient_id, (patient, _, delegate, _) in records.items():
            path = f"/api/v1/expedientes/{patient_id}"
            assert client.get(path).status_code == 401
            assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
            owner_response = client.get(path, headers={"Authorization": f"Bearer {tokens[patient.owner_id]}"})
            assert owner_response.status_code == 200 and owner_response.json() == {"id": patient_id}
            response = client.get(path, headers={"Authorization": f"Bearer {tokens[delegate]}"})
            if patient_id.endswith("-delegado"):
                assert response.status_code == 200 and response.json() == {"id": patient_id}
            else:
                assert response.status_code == 404
    print("Lectura por API con identidad OIDC y permisos por expediente verificada")


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Callback de prueba")

    def log_message(self, *_args):
        # Los parámetros de retorno contienen el código de autorización.
        return


with ThreadingHTTPServer(("127.0.0.1", 5173), CallbackHandler) as server:
    callback_thread = Thread(target=server.serve_forever, daemon=True)
    callback_thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            first = check_user(browser, "adulto-a")
            second = check_user(browser, "adulto-b")
            check_api_permissions(first, second)
            browser.close()
    finally:
        server.shutdown()
