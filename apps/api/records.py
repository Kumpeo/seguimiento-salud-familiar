"""Lectura de expedientes con identidad y permisos obtenidos del servidor."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .access_policy import Action, Grant, Patient, allows


@dataclass(frozen=True)
class RecordAccess:
    family_id: str
    patient: Patient
    grants: tuple[Grant, ...] = ()


class RecordSummary(BaseModel):
    id: str


def record_router(
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    """Recibe un verificador de tokens y una consulta de acceso del servidor."""
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    @router.get("/api/v1/expedientes/{patient_id}", response_model=RecordSummary)
    def read_record(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> RecordSummary:
        subject = authenticate(credentials.credentials) if credentials else None
        if subject is None:
            raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
        access = lookup(subject, patient_id)
        if access is None or not allows(
            subject, access.family_id, access.patient, Action.READ, access.grants, datetime.now(UTC)
        ):
            raise HTTPException(404, "Expediente no encontrado")
        return RecordSummary(id=access.patient.id)

    return router
