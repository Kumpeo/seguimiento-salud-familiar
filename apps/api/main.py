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
    """Configura la API clínica con sus dependencias reales (PostgreSQL y almacenamiento local)."""
    from functools import partial
    from pathlib import Path

    from .accounts import SessionAuthenticator, accounts_router
    from .clinical import clinical_router
    from .document_mirror import DocumentMirror
    from .document_storage import PrivateDocumentStorage
    from .documents import document_router
    from .encounters import encounter_router
    from .households import household_router
    from .observations import observation_router
    from .record_repository import audit_record_read, lookup_record
    from .record_maintenance import maintenance_router
    from .records import record_router
    from .reports import report_router

    dsn = environ.get("SALUD_RECORDS_DSN", "").strip()
    if not dsn:
        raise RuntimeError("Configuración incompleta: SALUD_RECORDS_DSN")
    session = SessionAuthenticator(dsn)
    pilot = FastAPI(title=app.title, version=app.version)
    pilot.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    pilot.add_api_route("/api/v1/health", health, response_model=Health)
    pilot.include_router(accounts_router(dsn))
    pilot.include_router(record_router(session, partial(lookup_record, dsn), partial(audit_record_read, dsn)))
    pilot.include_router(encounter_router(dsn, session, partial(lookup_record, dsn)))
    document_dir = environ.get("SALUD_DOCUMENT_STORAGE_DIR", "").strip()
    storage = PrivateDocumentStorage(
        Path(document_dir), max_bytes=int(environ.get("SALUD_DOCUMENT_MAX_BYTES", "10485760"))
    ) if document_dir else None
    mirror_dir = environ.get("SALUD_DOCUMENT_MIRROR_DIR", "").strip()
    pilot.include_router(document_router(
        dsn, session, partial(lookup_record, dsn), storage=storage,
        enable_ocr=environ.get("SALUD_SYNTHETIC_OCR") == "1",
        mirror=DocumentMirror(Path(mirror_dir)) if mirror_dir else None,
    ))
    pilot.include_router(observation_router(dsn, session, partial(lookup_record, dsn)))
    pilot.include_router(report_router(dsn, session, partial(lookup_record, dsn)))
    pilot.include_router(clinical_router(dsn, session, partial(lookup_record, dsn)))
    pilot.include_router(household_router(dsn, session))
    pilot.include_router(maintenance_router(dsn, session, partial(lookup_record, dsn)))
    # El acceso médico en línea (Puerta B) queda oculto en el MVP: sus rutas no se publican.
    return pilot
