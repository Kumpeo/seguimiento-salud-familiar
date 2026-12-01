import os
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from main import Health

hosts = [host.strip() for host in os.getenv("SALUD_PILOT_HOSTS", "").split(",")]
hosts = [host for host in hosts if host]
if not hosts or any("*" in host for host in hosts):
    raise RuntimeError("Define SALUD_PILOT_HOSTS con dominios exactos.")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts, www_redirect=False)
web = Path(__file__).resolve().parent / "web"


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    return Health(environment="pilot")


@app.get("/api/v1/ready")
def readiness() -> JSONResponse:
    database_url = os.getenv("SALUD_PILOT_DATABASE_URL")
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


# El modo remoto se activa expresamente una vez configurados PostgreSQL y OIDC.
if os.getenv("SALUD_INTEGRATED_PILOT") == "1":
    from fastapi.routing import APIRoute

    from apps.api.main import create_pilot_app

    clinical_app = create_pilot_app()
    for route in clinical_app.routes:
        if isinstance(route, APIRoute) and route.path != "/api/v1/health":
            app.router.routes.append(route)

app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")
