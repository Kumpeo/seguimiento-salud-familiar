"""Navegación real del piloto desde Vite, autenticada por el Keycloak de CI."""

import os
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

import httpx
import psycopg

from playwright.sync_api import expect, sync_playwright


def wait_ready(process, url):
    for _ in range(40):
        if process.poll() is not None:
            raise RuntimeError("El proceso del piloto terminó durante el arranque")
        try:
            if httpx.get(url, timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise RuntimeError("El proceso del piloto no respondió")


def check_web(user, password, otp_secret, previous_step, make_totp, second_login):
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:create_pilot_app", "--factory",
         "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    web = None
    try:
        wait_ready(api, "http://127.0.0.1:8000/api/v1/health")
        web = subprocess.Popen(
            ["node", "node_modules/vite/bin/vite.js", "--port", "5173", "--strictPort"],
            cwd=Path("apps/web"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wait_ready(web, "http://127.0.0.1:5173/")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            with browser.new_context(accept_downloads=True) as context:
                page = context.new_page()
                page.goto("http://127.0.0.1:5173/")
                page.get_by_role("button", name="Iniciar sesión en piloto").click()
                page.locator("#username").fill(user)
                page.locator("#password").fill(password)
                page.locator("#kc-login").click()
                expect(page.locator("#otp")).to_be_visible()
                while int(time.time()) // 30 <= previous_step:
                    time.sleep(1)
                code, _ = make_totp(otp_secret)
                page.locator("#otp").fill(code)
                page.locator("#kc-login").click()
                patient = page.get_by_label("Identificador del expediente ficticio")
                expect(patient).to_be_visible(timeout=20000)
                patient.fill("0-sin-permiso")
                page.get_by_role("button", name="Consultar encuentros").click()
                expect(page.get_by_text("Expediente autorizado")).to_be_visible()
                history = page.get_by_role("region", name="Consultar encuentros del piloto")
                expect(history.get_by_text("Especialidad ficticia", exact=True)).to_be_visible()
                nav = page.get_by_role("navigation", name="Módulos del expediente")

                nav.get_by_role("button", name="Documentos").click()
                documents = page.get_by_role("region", name="Documentos", exact=True)
                documents.get_by_role("button", name="Consultar documentos").click()
                expect(documents.get_by_text("application/pdf", exact=True)).to_be_visible()
                originals = [item for item in Path(os.environ["SALUD_DOCUMENT_STORAGE_DIR"]).iterdir() if item.is_file()]
                assert len(originals) == 1
                with page.expect_download(timeout=20000) as original_download:
                    documents.get_by_role("button", name="Descargar archivo").click()
                assert Path(original_download.value.path()).read_bytes() == originals[0].read_bytes()

                image = Path(os.environ["SALUD_CI_OCR_IMAGE"])
                documents.locator("#document-file").set_input_files(image)
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and response.url.endswith("/documentos"),
                    timeout=90000,
                ) as upload:
                    documents.get_by_role("button", name="Cargar documento").click()
                assert upload.value.status == 201, f"Carga ficticia: HTTP {upload.value.status}"
                expect(documents.get_by_text("Documento registrado.", exact=True)).to_be_visible()
                dsn = os.environ["SALUD_RECORDS_DSN"]
                with psycopg.connect(dsn) as connection:
                    [(document_id,)] = connection.execute(
                        "SELECT id FROM documents WHERE patient_id = %s AND sha256 = %s",
                        ("0-sin-permiso", sha256(image.read_bytes()).hexdigest()),
                    ).fetchall()
                documents.get_by_role("button", name="Extraer texto").click()
                review = documents.get_by_label("Texto para revisar")
                expect(review).to_have_value("Consulta ficticia", timeout=20000)
                with psycopg.connect(dsn) as connection:
                    assert connection.execute(
                        "SELECT count(*) FROM document_ocr_reviews WHERE document_id = %s", (document_id,),
                    ).fetchone() == (0,)
                review.fill("Consulta ficticia corregida")
                documents.get_by_role("button", name="Confirmar y guardar revisión").click()
                expect(documents.get_by_text("Revisión guardada.", exact=True)).to_be_visible()
                with psycopg.connect(dsn) as connection:
                    assert connection.execute(
                        "SELECT reviewed_text FROM document_ocr_reviews WHERE document_id = %s", (document_id,),
                    ).fetchall() == [("Consulta ficticia corregida",)]

                documents.get_by_role("button", name="Ver revisión guardada").click()
                saved_review = documents.get_by_role("region", name="Revisión OCR guardada")
                expect(saved_review.get_by_text("Consulta ficticia corregida", exact=True)).to_be_visible()
                expect(saved_review.get_by_text(f"Documento de origen {document_id}", exact=True)).to_be_visible()

                nav.get_by_role("button", name="Exámenes").click()
                results = page.get_by_role("region", name="Resultados independientes")
                results.get_by_role("button", name="Consultar registros").click()
                expect(results.get_by_text("Variable ficticia", exact=True)).to_be_visible()

                nav.get_by_role("button", name="Medicamentos").click()
                uses = page.get_by_role("region", name="Uso declarado de medicamentos")
                uses.get_by_role("button", name="Consultar registros").click()
                expect(uses.locator(".encounter-list").get_by_text("no_consumido", exact=True)).to_be_visible()

                nav.get_by_role("button", name="Mediciones").click()
                dashboard = page.get_by_role("region", name="Dashboard descriptivo")
                dashboard.get_by_label("Tipo de medición").fill("serie-ficticia")
                dashboard.get_by_label("Unidad exacta").fill("unidad")
                dashboard.get_by_role("button", name="Consultar serie").click()
                expect(dashboard.get_by_text("2 mediciones")).to_be_visible()

                nav.get_by_role("button", name="Informes").click()
                with page.expect_download(timeout=20000) as download:
                    page.get_by_role("button", name="Generar y descargar PDF").click()
                assert Path(download.value.path()).read_bytes().startswith(b"%PDF-")
                page.get_by_role("button", name="Cambiar de cuenta").click()
                page.locator("#kc-logout").click()
                page.wait_for_url("http://127.0.0.1:5173/")
                expect(nav).not_to_be_visible()
                page.get_by_role("button", name="Iniciar sesión en piloto").click()
                expect(page.locator("#username")).to_be_visible()
                expect(page.locator("#password")).to_be_visible()
                second_user, second_password, second_secret, second_step = second_login
                page.locator("#username").fill(second_user)
                page.locator("#password").fill(second_password)
                page.locator("#kc-login").click()
                expect(page.locator("#otp")).to_be_visible()
                while int(time.time()) // 30 <= second_step:
                    time.sleep(1)
                code, _ = make_totp(second_secret)
                page.locator("#otp").fill(code)
                page.locator("#kc-login").click()
                patient = page.get_by_label("Identificador del expediente ficticio")
                expect(patient).to_be_visible(timeout=20000)
                patient.fill("5-sin-permiso")
                page.get_by_role("button", name="Consultar encuentros").click()
                expect(page.get_by_text("Expediente autorizado")).to_be_visible()
                nav.get_by_role("button", name="Informes").click()
                with page.expect_download(timeout=20000) as second_download:
                    page.get_by_role("button", name="Generar y descargar PDF").click()
                assert Path(second_download.value.path()).read_bytes().startswith(b"%PDF-")
                patient.fill("2-otra-familia")
                page.get_by_role("button", name="Consultar encuentros").click()
                expect(history.get_by_role("status")).to_have_text("Expediente no disponible para esta sesión.")
                expect(nav).not_to_be_visible()
            browser.close()
    finally:
        for process in (web, api):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    print("Navegación real autenticada de módulos y descarga PDF verificadas.")
