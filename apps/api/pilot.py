import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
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


@app.get("/")
def index() -> FileResponse:
    return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")
