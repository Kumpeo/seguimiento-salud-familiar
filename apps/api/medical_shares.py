"""API de invitación y lectura nominal, habilitada solo por configuración del piloto."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .access_policy import Action, allows
from .encounters import EncounterSummary
from .medical_share_repository import activate_share, audit_share, create_share, read_shared_encounters, revoke_share
from .records import RecordAccess


class ShareCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    expires_at: AwareDatetime
    encounter_ids: list[UUID] = Field(min_length=1, max_length=100)


class ShareSummary(BaseModel):
    id: UUID
    state: str


def medical_share_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
    verify_recipient: Callable[[str], tuple[str, str] | None],
) -> APIRouter:
    """Las dependencias verifican identidad nominal y correo fuera de la solicitud clínica."""
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def authorize_family(patient_id: str, token: HTTPAuthorizationCredentials | None, action: str) -> str:
        actor = authenticate(token.credentials) if token else None
        access = lookup(actor, patient_id) if actor is not None else None
        if actor and access and allows(
            actor, access.family_id, access.patient, Action.SHARE, access.grants, datetime.now(UTC)
        ):
            return actor
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            audit_share(conn, action, actor)
        if actor is None:
            raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
        raise HTTPException(404, "Expediente no encontrado")

    @router.post("/api/v1/expedientes/{patient_id}/shares", response_model=ShareSummary, status_code=201)
    def invite(
        patient_id: str,
        payload: ShareCreate,
        response: Response,
        token: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> ShareSummary:
        actor = authorize_family(patient_id, token, "create")
        if payload.expires_at <= datetime.now(UTC):
            raise HTTPException(422, "La invitación debe vencer en el futuro")
        share_id = uuid4()
        try:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                create_share(
                    conn, patient_id, actor, share_id, payload.recipient_email,
                    payload.expires_at, payload.encounter_ids,
                )
        except psycopg.errors.ForeignKeyViolation:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                audit_share(conn, "create", actor)
            raise HTTPException(404, "Recurso no disponible") from None
        response.headers["Cache-Control"] = "no-store"
        return ShareSummary(id=share_id, state="pending")

    @router.post("/api/v1/expedientes/{patient_id}/shares/{share_id}/revoke", response_model=ShareSummary)
    def revoke(
        patient_id: str,
        share_id: UUID,
        response: Response,
        token: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> ShareSummary:
        actor = authorize_family(patient_id, token, "revoke")
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            revoked = revoke_share(conn, patient_id, share_id, actor)
        if not revoked:
            raise HTTPException(404, "Invitación no disponible")
        response.headers["Cache-Control"] = "no-store"
        return ShareSummary(id=share_id, state="revoked")

    @router.post("/api/v1/shares/{share_id}/activate", response_model=ShareSummary)
    def activate(
        share_id: UUID,
        response: Response,
        token: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> ShareSummary:
        identity = verify_recipient(token.credentials) if token else None
        if identity is None:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                audit_share(conn, "activate", None)
            raise HTTPException(401, "Se requiere identidad nominal verificada")
        actor, email = identity
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            activated = activate_share(conn, share_id, actor, email)
        if not activated:
            raise HTTPException(404, "Invitación no disponible")
        response.headers["Cache-Control"] = "no-store"
        return ShareSummary(id=share_id, state="active")

    @router.get("/api/v1/shares/{share_id}/encounters", response_model=list[EncounterSummary])
    def read(
        share_id: UUID,
        response: Response,
        token: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> list[EncounterSummary]:
        identity = verify_recipient(token.credentials) if token else None
        if identity is None:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                audit_share(conn, "read", None)
            raise HTTPException(401, "Se requiere identidad nominal verificada")
        actor, _email = identity
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            rows = read_shared_encounters(conn, share_id, actor)
        if rows is None:
            raise HTTPException(404, "Invitación no disponible")
        response.headers["Cache-Control"] = "no-store"
        return [EncounterSummary.model_validate(row) for row in rows]

    return router
