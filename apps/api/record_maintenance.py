"""Anulación auditada, consulta de auditoría y exportación de un expediente."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Query, Security
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import sql
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

from .access_policy import Action, allows
from .records import RecordAccess

VOIDABLE = (
    "encounters", "observations", "exam_orders", "exam_results",
    "medication_orders", "medication_acquisitions", "medication_uses", "documents",
    "allergies", "immunizations",
)
ResourceType = Literal[
    "encounters", "observations", "exam_orders", "exam_results",
    "medication_orders", "medication_acquisitions", "medication_uses", "documents",
    "allergies", "immunizations",
]
EXPORT_TABLES = (
    ("encuentros", "encounters", "occurred_at"),
    ("mediciones", "observations", "measured_at"),
    ("ordenes_examen", "exam_orders", "ordered_at"),
    ("resultados_examen", "exam_results", "created_at"),
    ("prescripciones", "medication_orders", "created_at"),
    ("adquisiciones", "medication_acquisitions", "created_at"),
    ("usos_declarados", "medication_uses", "created_at"),
    ("alergias", "allergies", "created_at"),
    ("vacunas", "immunizations", "created_at"),
)
DOCUMENT_FIELDS = "id, mime, size_bytes, sha256, source, document_date, uploaded_at, verification"


class VoidCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    resource_type: ResourceType
    resource_id: UUID
    reason: str = Field(min_length=3, max_length=500)
    replaced_by: UUID | None = None


class VoidView(BaseModel):
    resource_type: str
    resource_id: UUID
    voided_at: datetime
    replaced_by: UUID | None


class AuditEvent(BaseModel):
    occurred_at: datetime
    actor: str
    action: str
    resource: str | None
    outcome: str


def _audit(conn, actor, family_id, record_id, action, outcome, target=None) -> None:
    conn.execute(
        """
        INSERT INTO household_audit (actor_subject, family_id, record_id, action, target, outcome)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (actor, family_id, record_id, action, target, outcome),
    )


def _json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    raise TypeError(type(value).__name__)


def maintenance_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def authorize(credentials, patient_id: str, action: Action, audit_action: str, target=None) -> RecordAccess:
        subject = authenticate(credentials.credentials) if credentials else None
        if subject is None:
            raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
        access = lookup(subject, patient_id)
        if access is None or not allows(
            subject, access.family_id, access.patient, action, access.grants, datetime.now(UTC)
        ):
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                _audit(conn, subject, access.family_id if access else None,
                       access.patient.id if access else None, audit_action, "denied", target)
            raise HTTPException(404, "Expediente no encontrado")
        return access

    @router.post("/api/v1/expedientes/{patient_id}/anulaciones", response_model=VoidView, status_code=201)
    def void_entry(
        patient_id: str,
        payload: VoidCreate,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> VoidView:
        target = f"{payload.resource_type}:{payload.resource_id}"
        access = authorize(credentials, patient_id, Action.WRITE, "void", target)
        subject = authenticate(credentials.credentials)
        table = sql.Identifier(payload.resource_type + "_all")
        now = datetime.now(UTC)
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            if payload.replaced_by is not None and (
                payload.replaced_by == payload.resource_id
                or conn.execute(
                    sql.SQL("SELECT 1 FROM {} WHERE id = %s AND patient_id = %s AND voided_at IS NULL").format(table),
                    (payload.replaced_by, access.patient.id),
                ).fetchone() is None
            ):
                _audit(conn, subject, access.family_id, access.patient.id, "void", "denied", target)
                conn.commit()
                raise HTTPException(422, "El registro de reemplazo no es válido")
            row = conn.execute(
                sql.SQL(
                    """
                    UPDATE {} SET voided_at = %s, voided_by = %s, void_reason = %s, replaced_by = %s
                    WHERE id = %s AND patient_id = %s AND voided_at IS NULL
                    RETURNING id, voided_at, replaced_by
                    """
                ).format(table),
                (now, subject, payload.reason, payload.replaced_by, payload.resource_id, access.patient.id),
            ).fetchone()
            if row is None:
                _audit(conn, subject, access.family_id, access.patient.id, "void", "denied", target)
                conn.commit()
                raise HTTPException(404, "Registro no encontrado")
            _audit(conn, subject, access.family_id, access.patient.id, "void", "allowed", target)
        return VoidView(resource_type=payload.resource_type, resource_id=row["id"],
                        voided_at=row["voided_at"], replaced_by=row["replaced_by"])

    @router.get("/api/v1/expedientes/{patient_id}/auditoria", response_model=list[AuditEvent])
    def read_audit(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[AuditEvent]:
        access = authorize(credentials, patient_id, Action.AUDIT, "read_audit")
        subject = authenticate(credentials.credentials)
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            rows = conn.execute(
                """
                WITH events AS (
                    SELECT occurred_at, actor_subject, 'leer expediente' AS action, NULL AS resource, outcome
                    FROM record_read_audit WHERE record_id = %(record)s
                    UNION ALL
                    SELECT occurred_at, actor_subject,
                           CASE action WHEN 'read' THEN 'leer ' ELSE 'crear ' END || resource_type,
                           resource_id::text, outcome
                    FROM resource_audit WHERE record_id = %(record)s
                    UNION ALL
                    SELECT occurred_at, actor_subject, action, target, outcome
                    FROM household_audit WHERE record_id = %(record)s
                )
                SELECT e.occurred_at, coalesce(m.display_name, 'Cuenta sin nombre') AS actor,
                       e.action, e.resource, e.outcome
                FROM events e
                LEFT JOIN record_memberships m
                  ON m.account_id = e.actor_subject AND m.family_id = %(family)s
                ORDER BY e.occurred_at DESC
                LIMIT %(limit)s
                """,
                {"record": access.patient.id, "family": access.family_id, "limit": limit},
            ).fetchall()
            _audit(conn, subject, access.family_id, access.patient.id, "read_audit", "allowed")
        return [AuditEvent(**row) for row in rows]

    @router.get("/api/v1/expedientes/{patient_id}/exportacion")
    def export_record(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> Response:
        access = authorize(credentials, patient_id, Action.REPORT, "export")
        subject = authenticate(credentials.credentials)
        exported_at = datetime.now(UTC)
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            record = conn.execute(
                "SELECT id, display_name, is_minor, birth_date FROM records WHERE id = %s",
                (access.patient.id,),
            ).fetchone()
            content: dict = {
                "formato": "salud-familiar-exportacion",
                "version": 1,
                "exportado_en": exported_at,
                "expediente": record,
                "nota": "Incluye solo registros vigentes. Los originales se descargan desde Documentos.",
            }
            for label, table, order in EXPORT_TABLES:
                content[label] = conn.execute(
                    sql.SQL("SELECT * FROM {} WHERE patient_id = %s ORDER BY {}, id").format(
                        sql.Identifier(table), sql.Identifier(order)
                    ),
                    (access.patient.id,),
                ).fetchall()
            content["documentos"] = conn.execute(
                f"SELECT {DOCUMENT_FIELDS} FROM documents WHERE patient_id = %s ORDER BY uploaded_at, id",
                (access.patient.id,),
            ).fetchall()
            _audit(conn, subject, access.family_id, access.patient.id, "export", "allowed")
        body = json.dumps(content, default=_json_default, ensure_ascii=False, indent=2)
        filename = f"expediente-{access.patient.id}-{exported_at:%Y%m%d}.json"
        return Response(
            body, media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
        )

    return router


__all__ = ["VOIDABLE", "maintenance_router"]
