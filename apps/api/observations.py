"""Rutas auditadas para mediciones y series descriptivas."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Query, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from .access_policy import Action, allows
from .observation_repository import Observation, insert_observation, list_observations
from .records import ReadOutcome, RecordAccess, require_record_read
from .resource_audit import insert_resource_audit

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    type: Label
    value: Decimal = Field(max_digits=24, decimal_places=10)
    unit: Label
    measured_at: AwareDatetime
    method: Label | None = None
    source_id: UUID | None = None


class ObservationSummary(ObservationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class DashboardSeries(BaseModel):
    type: str
    unit: str
    series: list[ObservationSummary]
    count: int
    min: Decimal | None
    max: Decimal | None
    average: Decimal | None


def observation_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def audit_read(subject: str | None, patient_id: str | None, outcome: ReadOutcome) -> None:
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            insert_resource_audit(
                conn, subject=subject, patient_id=patient_id, resource_type="observation",
                resource_id=None, action="read", outcome=outcome,
            )

    @router.get("/api/v1/expedientes/{patient_id}/dashboard", response_model=DashboardSeries)
    def dashboard(
        patient_id: str,
        type: Annotated[Label, Query()],
        unit: Annotated[Label, Query()],
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        limit: int = Query(default=500, ge=1, le=1000),
    ) -> DashboardSeries:
        patient = require_record_read(patient_id, credentials, authenticate, lookup, audit_read)
        rows = list_observations(dsn, patient.id, type=type, unit=unit, limit=limit)
        values = [row.value for row in rows]
        return DashboardSeries(
            type=type, unit=unit, series=[ObservationSummary.model_validate(row) for row in rows],
            count=len(values), min=min(values, default=None), max=max(values, default=None),
            average=sum(values) / len(values) if values else None,
        )

    @router.post("/api/v1/expedientes/{patient_id}/observaciones", response_model=ObservationSummary, status_code=201)
    def create_observation(
        patient_id: str,
        payload: ObservationCreate,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> ObservationSummary:
        subject = authenticate(credentials.credentials) if credentials else None
        access = lookup(subject, patient_id) if subject is not None else None
        if subject is None or access is None or not allows(
            subject, access.family_id, access.patient, Action.WRITE, access.grants, datetime.now(UTC)
        ):
            outcome = ReadOutcome.UNAUTHENTICATED if subject is None else ReadOutcome.DENIED
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_resource_audit(
                    conn, subject=subject, patient_id=None, resource_type="observation",
                    resource_id=None, action="create", outcome=outcome,
                )
            if subject is None:
                raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
            raise HTTPException(404, "Expediente no encontrado")

        row = Observation(id=uuid4(), **payload.model_dump())
        try:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_observation(conn, access.patient.id, row)
                insert_resource_audit(
                    conn, subject=subject, patient_id=access.patient.id, resource_type="observation",
                    resource_id=row.id, action="create", outcome=ReadOutcome.ALLOWED,
                )
        except psycopg.errors.ForeignKeyViolation:
            raise HTTPException(422, "Referencia documental no válida") from None
        return ObservationSummary.model_validate(row)

    return router
