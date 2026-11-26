"""Consulta auditada de metadatos documentales del expediente."""

from collections.abc import Callable
from datetime import date
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from .document_repository import list_documents
from .records import ReadOutcome, RecordAccess, require_record_read
from .resource_audit import insert_resource_audit


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sha256: str
    mime: str
    size_bytes: int
    source: str
    document_date: date | None
    verification: str


def document_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def audit(subject: str | None, patient_id: str | None, outcome: ReadOutcome) -> None:
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            insert_resource_audit(
                conn,
                subject=subject,
                patient_id=patient_id,
                resource_type="document",
                resource_id=None,
                action="read",
                outcome=outcome,
            )

    @router.get("/api/v1/expedientes/{patient_id}/documentos", response_model=list[DocumentSummary])
    def read_documents(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[DocumentSummary]:
        patient = require_record_read(patient_id, credentials, authenticate, lookup, audit)
        return [DocumentSummary.model_validate(row) for row in list_documents(dsn, patient.id, limit=limit)]

    return router
