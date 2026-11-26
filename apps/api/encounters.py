"""Consulta auditada de encuentros del expediente."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict

from .encounter_repository import list_encounters
from .records import ReadOutcome, RecordAccess, require_record_read
from .resource_audit import insert_resource_audit


class EncounterSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    occurred_at: datetime
    specialty: str | None
    practitioner: str | None
    notes: str | None


def encounter_router(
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
                resource_type="encounter",
                resource_id=None,
                action="read",
                outcome=outcome,
            )

    @router.get("/api/v1/expedientes/{patient_id}/encuentros", response_model=list[EncounterSummary])
    def read_encounters(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[EncounterSummary]:
        patient = require_record_read(patient_id, credentials, authenticate, lookup, audit)
        return [EncounterSummary.model_validate(row) for row in list_encounters(dsn, patient.id, limit=limit)]

    return router
