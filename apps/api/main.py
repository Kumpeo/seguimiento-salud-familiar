from os import environ

from fastapi import FastAPI
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(title="Seguimiento de Salud Familiar", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class Health(BaseModel):
    status: str = "ok"
    environment: str = "local"


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    return Health()


def create_pilot_app():
    """Configura el servicio sintético de expedientes con sus dependencias reales."""
    from functools import partial

    from .clinical import clinical_router
    from .medical_shares import medical_share_router
    from .documents import document_router
    from .encounters import encounter_router
    from .identity import TokenVerifier
    from .record_repository import audit_record_read, lookup_record
    from .records import record_router

    settings = {
        name: environ.get(name, "").strip()
        for name in ("SALUD_RECORDS_DSN", "SALUD_OIDC_ISSUER", "SALUD_OIDC_MFA_ACR")
    }
    missing = [name for name, value in settings.items() if not value]
    if missing:
        raise RuntimeError("Configuración del piloto incompleta: " + ", ".join(missing))

    dsn = settings["SALUD_RECORDS_DSN"]
    verifier = TokenVerifier(settings["SALUD_OIDC_ISSUER"], settings["SALUD_OIDC_MFA_ACR"])
    pilot = FastAPI(title=app.title, version=app.version)
    pilot.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    pilot.add_api_route("/api/v1/health", health, response_model=Health)
    pilot.include_router(record_router(verifier, partial(lookup_record, dsn), partial(audit_record_read, dsn)))
    pilot.include_router(encounter_router(dsn, verifier, partial(lookup_record, dsn)))
    pilot.include_router(document_router(dsn, verifier, partial(lookup_record, dsn)))
    pilot.include_router(clinical_router(dsn, verifier, partial(lookup_record, dsn)))
    if environ.get("SALUD_SYNTHETIC_MEDICAL_SHARES") == "1":
        pilot.include_router(medical_share_router(dsn, verifier, partial(lookup_record, dsn), verifier.verified_recipient))
    return pilot
