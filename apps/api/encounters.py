"""Consulta auditada de encuentros del expediente."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .access_policy import Action, allows
from .encounter_repository import Encounter, insert_encounter, list_encounters
from .records import ReadOutcome, RecordAccess, require_record_read
from .resource_audit import insert_resource_audit


class EncounterSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    occurred_at: datetime
    specialty: str | None
    practitioner: str | None
    notes: str | None


class EncounterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occurred_at: AwareDatetime
    specialty: str | None = Field(default=None, max_length=200)
    practitioner: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=10000)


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

    @router.post("/api/v1/expedientes/{patient_id}/encuentros", response_model=EncounterSummary, status_code=201)
    def create_encounter(
        patient_id: str,
        payload: EncounterCreate,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> EncounterSummary:
        subject = authenticate(credentials.credentials) if credentials else None
        access = lookup(subject, patient_id) if subject is not None else None
        if subject is None or access is None or not allows(
            subject, access.family_id, access.patient, Action.WRITE, access.grants, datetime.now(UTC)
        ):
            outcome = ReadOutcome.UNAUTHENTICATED if subject is None else ReadOutcome.DENIED
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_resource_audit(
                    conn, subject=subject, patient_id=None, resource_type="encounter",
                    resource_id=None, action="create", outcome=outcome,
                )
            if subject is None:
                raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
            raise HTTPException(404, "Expediente no encontrado")

        encounter = Encounter(id=uuid4(), **payload.model_dump())
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            insert_encounter(conn, access.patient.id, encounter)
            insert_resource_audit(
                conn, subject=subject, patient_id=access.patient.id, resource_type="encounter",
                resource_id=encounter.id, action="create", outcome=ReadOutcome.ALLOWED,
            )
        return EncounterSummary.model_validate(encounter)

    return router
