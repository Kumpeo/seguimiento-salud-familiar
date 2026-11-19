"""Ejercita el flujo OIDC y TOTP únicamente contra el Keycloak local de CI."""
import base64
import hashlib
import hmac
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import expect, sync_playwright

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
        "scope": "openid",
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
    }))
    page.locator("#username").fill(name)
    page.locator("#password").fill(password)
    page.locator("#kc-login").click()
    return state


def check_callback(page, state):
    page.wait_for_url(lambda url: url.startswith(CALLBACK + "?"))
    query = parse_qs(urlparse(page.url).query)
    assert query.get("state") == [state] and "code" in query and "error" not in query


def check_user(browser, name):
    initial = os.environ["SALUD_CI_INITIAL_PASSWORD"]
    final = secrets.token_urlsafe(32)
    with browser.new_context() as ctx:
        page = ctx.new_page()
        state = start(page, name, initial)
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
        state = start(page, name, final)
        challenge = page.locator("#otp")
        expect(challenge).to_be_visible()
        while int(time.time()) // 30 <= step:
            time.sleep(1)
        code, _ = totp(secret)
        challenge.fill(code)
        page.locator("#kc-login").click()
        check_callback(page, state)
    print(f"{name}: inscripción y segundo factor verificados")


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
            for username in ("adulto-a", "adulto-b"):
                check_user(browser, username)
            browser.close()
    finally:
        server.shutdown()
