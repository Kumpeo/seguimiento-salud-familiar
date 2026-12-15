"""Ejercita el flujo OIDC y TOTP únicamente contra el Keycloak local de CI."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import psycopg
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from apps.api.access_policy import Action, Grant, Patient, allows
from apps.api.main import create_pilot_app
from apps.api.migrate_records import migrate
from infra.identity.check_clinical import check_clinical
from infra.identity.check_web import check_web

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


def start(page, name, password, acr="1"):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    state = secrets.token_urlsafe(24)
    page.goto(ISSUER + "/protocol/openid-connect/auth?" + urlencode({
        "client_id": "salud-familiar-web",
        "redirect_uri": CALLBACK,
        "response_type": "code",
        "scope": "openid profile email",
        "acr_values": acr,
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
        state, enrollment_verifier = start(page, name, initial)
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
        enrollment_token = exchange_token(check_callback(page, state), enrollment_verifier)

    with browser.new_context() as ctx:
        page = ctx.new_page()
        state, verifier = start(page, name, final, acr="2")
        challenge = page.locator("#otp")
        expect(challenge).to_be_visible()
        while int(time.time()) // 30 <= step:
            time.sleep(1)
        code, step = totp(secret)
        challenge.fill(code)
        page.locator("#kc-login").click()
        code = check_callback(page, state)
        token = exchange_token(code, verifier)
        identity = userinfo(token)
        assert identity and identity.get("preferred_username") == name
        subject = identity.get("sub")
        assert isinstance(subject, str) and subject
    print(f"{name}: inscripción y segundo factor verificados")
    return subject, token, enrollment_token, final, secret, step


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


def seed_records(dsn, first, second):
    scenarios = {}
    migrate(dsn)
    migrate(dsn)
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.executemany("INSERT INTO record_accounts VALUES (%s)", [(first,), (second,)])
        for owner, delegate in ((first, second), (second, first)):
            check_record_permissions(owner, delegate)
            for case in ("sin-permiso", "delegado", "otra-familia", "revocado", "vencido"):
                patient_id = f"{len(scenarios)}-{case}"
                family_id = f"familia-{patient_id}"
                scenarios[patient_id] = (owner, delegate, case)
                cur.execute("INSERT INTO record_families VALUES (%s)", (family_id,))
                cur.execute("INSERT INTO record_memberships VALUES (%s, %s)", (family_id, owner))
                if case != "otra-familia":
                    cur.execute("INSERT INTO record_memberships VALUES (%s, %s)", (family_id, delegate))
                cur.execute("INSERT INTO records VALUES (%s, %s, false, %s)", (patient_id, family_id, owner))
                if case != "sin-permiso":
                    now = datetime.now(timezone.utc)
                    expires = now if case == "vencido" else now + timedelta(minutes=5)
                    cur.execute(
                        "INSERT INTO record_grants VALUES (%s, %s, 'read', %s, %s, %s)",
                        (patient_id, delegate, now - timedelta(minutes=1), expires, case == "revocado"),
                    )
    return scenarios


def check_api_permissions(first, second):
    dsn = os.environ["SALUD_RECORDS_CI_DSN"]
    scenarios = seed_records(dsn, first[0], second[0])
    os.environ["SALUD_RECORDS_DSN"] = dsn
    os.environ["SALUD_OIDC_ISSUER"] = ISSUER
    os.environ["SALUD_OIDC_MFA_ACR"] = "2"
    app = create_pilot_app()
    expected_audit = Counter()
    tokens = {first[0]: first[1], second[0]: second[1]}
    with TestClient(app) as client:
        for subject, _, enrollment_token in (first, second):
            patient_id = next(key for key, scenario in scenarios.items() if scenario[0] == subject)
            response = client.get(
                f"/api/v1/expedientes/{patient_id}",
                headers={"Authorization": f"Bearer {enrollment_token}"},
            )
            assert response.status_code == 401
            expected_audit[(None, None, "unauthenticated")] += 1
        for patient_id, (owner, delegate, case) in scenarios.items():
            path = f"/api/v1/expedientes/{patient_id}"
            assert client.get(path).status_code == 401
            assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
            expected_audit[(None, None, "unauthenticated")] += 2
            owner_response = client.get(path, headers={"Authorization": f"Bearer {tokens[owner]}"})
            assert owner_response.status_code == 200 and owner_response.json() == {"id": patient_id}
            expected_audit[(owner, patient_id, "allowed")] += 1
            response = client.get(path, headers={"Authorization": f"Bearer {tokens[delegate]}"})
            if case == "delegado":
                assert response.status_code == 200 and response.json() == {"id": patient_id}
                expected_audit[(delegate, patient_id, "allowed")] += 1
            else:
                assert response.status_code == 404
                audited_id = None if case == "otra-familia" else patient_id
                expected_audit[(delegate, audited_id, "denied")] += 1
        path = f"/api/v1/expedientes/{patient_id}"
        # Simula una indisponibilidad de la tabla en la base desechable de CI.
        with psycopg.connect(dsn) as conn:
            conn.execute("ALTER TABLE record_read_audit RENAME TO record_read_audit_unavailable")
        response = client.get(path, headers={"Authorization": f"Bearer {tokens[owner]}"})
        assert response.status_code == 503
    with psycopg.connect(dsn) as conn:
        actual_audit = conn.execute(
            "SELECT actor_subject, record_id, outcome FROM record_read_audit_unavailable"
        ).fetchall()
    assert Counter(actual_audit) == expected_audit
    with psycopg.connect(dsn) as conn:
        conn.execute("ALTER TABLE record_read_audit_unavailable RENAME TO record_read_audit")
    print("Auditoría de lectura y bloqueo ante indisponibilidad verificados")
    print("Lectura por API con identidad OIDC y permisos en PostgreSQL verificada")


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
            check_api_permissions(first[:3], second[:3])
            check_clinical(os.environ["SALUD_RECORDS_DSN"], first[:3], second[:3])
            browser.close()
    finally:
        server.shutdown()

# El puerto del callback debe estar libre antes de iniciar Vite.
check_web("adulto-a", first[3], first[4], first[5], totp, ("adulto-b", *second[3:6]))
