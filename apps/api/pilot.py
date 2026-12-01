import os
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .main import Health, create_pilot_app

hosts = [host.strip() for host in os.getenv("SALUD_PILOT_HOSTS", "").split(",")]
hosts = [host for host in hosts if host]
if not hosts or any("*" in host for host in hosts):
    raise RuntimeError("Define SALUD_PILOT_HOSTS con dominios exactos.")

mode = os.getenv("SALUD_PILOT_MODE", "connectivity")
if mode == "synthetic":
    if not os.getenv("SALUD_OIDC_ISSUER", "").startswith("https://"):
        raise RuntimeError("El emisor remoto debe usar HTTPS.")
    app = create_pilot_app(allowed_hosts=hosts, remote=True)
elif mode == "connectivity":
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts, www_redirect=False)
else:
    raise RuntimeError("Modo de piloto no permitido.")
web = Path(__file__).resolve().parents[2] / "web"


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    return Health(environment="pilot")


@app.get("/api/v1/ready")
def readiness() -> JSONResponse:
    database_url = os.getenv("SALUD_RECORDS_DSN" if mode == "synthetic" else "SALUD_PILOT_DATABASE_URL")
    status = "unavailable"
    if database_url:
        try:
            with psycopg.connect(database_url, connect_timeout=3, autocommit=True) as conn:
                conn.execute("SELECT 1").fetchone()
            status = "ok"
        except psycopg.Error:
            pass
    return JSONResponse(
        {"status": status},
        status_code=200 if status == "ok" else 503,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")
