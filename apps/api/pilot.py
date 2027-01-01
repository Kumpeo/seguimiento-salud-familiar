import os
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from main import Health

hosts = [host.strip() for host in os.getenv("SALUD_PILOT_HOSTS", "").split(",")]
hosts = [host for host in hosts if host]
if not hosts or any("*" in host for host in hosts):
    raise RuntimeError("Define SALUD_PILOT_HOSTS con dominios exactos.")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts, www_redirect=False)
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Sin proxy delante (Tailscale entrega HTTPS directo a la app), los encabezados de
# seguridad los pone la propia aplicación.
SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' blob: data:; frame-src 'self' blob:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'; worker-src 'self'; manifest-src 'self'"
    ),
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response

integrated_pilot = os.getenv("SALUD_INTEGRATED_PILOT") == "1"
web = Path(__file__).resolve().parent / "web"


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    return Health(environment="pilot")


@app.get("/api/v1/ready")
def readiness() -> JSONResponse:
    dsn_variable = "SALUD_RECORDS_DSN" if integrated_pilot else "SALUD_PILOT_DATABASE_URL"
    database_url = os.getenv(dsn_variable)
    probe = "SELECT 1 FROM records LIMIT 0" if integrated_pilot else "SELECT 1"
    status = "unavailable"
    if database_url:
        try:
            with psycopg.connect(database_url, connect_timeout=3, autocommit=True) as conn:
                conn.execute(probe)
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


# Archivos de la app instalable (PWA) en la raíz del sitio.
PUBLIC_FILES = {
    "manifest.webmanifest": "application/manifest+json",
    "sw.js": "text/javascript",
    "icono.svg": "image/svg+xml",
    "icono-192.png": "image/png",
    "icono-512.png": "image/png",
    "apple-touch-icon.png": "image/png",
}


def _public_file(name: str):
    def serve() -> FileResponse:
        return FileResponse(web / name, media_type=PUBLIC_FILES[name], headers={"Cache-Control": "no-cache"})
    return serve


for _name in PUBLIC_FILES:
    app.add_api_route("/" + _name, _public_file(_name), methods=["GET"], include_in_schema=False)


# El modo clínico se activa expresamente una vez configurado PostgreSQL.
if integrated_pilot:
    from fastapi.routing import APIRoute

    from apps.api.main import create_pilot_app

    # En servicios sin consola (como Render gratuito) las migraciones corren al arrancar.
    # Son idempotentes y usan un bloqueo, así que dos arranques simultáneos no chocan.
    if os.getenv("SALUD_MIGRATE_ON_START") == "1":
        from apps.api.migrate_records import migrate

        migrate(os.environ["SALUD_RECORDS_DSN"])

    clinical_app = create_pilot_app()
    for route in clinical_app.routes:
        if isinstance(route, APIRoute) and route.path != "/api/v1/health":
            app.router.routes.append(route)

app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")
