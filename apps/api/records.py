"""Lectura de expedientes con identidad y permisos obtenidos del servidor."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from fastapi import APIRouter, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .access_policy import Action, Grant, Patient, allows


@dataclass(frozen=True)
class RecordAccess:
    family_id: str
    patient: Patient
    grants: tuple[Grant, ...] = ()


class ReadOutcome(StrEnum):
    ALLOWED = "allowed"
    DENIED = "denied"
    UNAUTHENTICATED = "unauthenticated"


class RecordSummary(BaseModel):
    id: str


def require_record_read(
    patient_id: str,
    credentials: HTTPAuthorizationCredentials | None,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
    audit: Callable[[str | None, str | None, ReadOutcome], None],
) -> Patient:
    """Autoriza la lectura y exige que quede auditada antes de devolver el expediente."""
    subject = authenticate(credentials.credentials) if credentials else None
    if subject is None:
        audit(None, None, ReadOutcome.UNAUTHENTICATED)
        raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
    access = lookup(subject, patient_id)
    if access is None or not allows(
        subject, access.family_id, access.patient, Action.READ, access.grants, datetime.now(UTC)
    ):
        audit(subject, access.patient.id if access else None, ReadOutcome.DENIED)
        raise HTTPException(404, "Expediente no encontrado")
    audit(subject, access.patient.id, ReadOutcome.ALLOWED)
    return access.patient


def record_router(
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
    audit: Callable[[str | None, str | None, ReadOutcome], None],
) -> APIRouter:
    """Recibe las dependencias de identidad, acceso y auditoría del servidor."""
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    @router.get("/api/v1/expedientes/{patient_id}", response_model=RecordSummary)
    def read_record(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> RecordSummary:
        patient = require_record_read(patient_id, credentials, authenticate, lookup, audit)
        return RecordSummary(id=patient.id)

    return router
