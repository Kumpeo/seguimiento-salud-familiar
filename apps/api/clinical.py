"""Contratos y rutas de exámenes, tratamiento, alergias y vacunas."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, HTTPException, Query, Security
from fastapi.security import HTTPBearer
from psycopg import sql
from psycopg.rows import dict_row
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .access_policy import Action, allows
from .records import ReadOutcome, RecordAccess
from .resource_audit import insert_resource_audit


class WriteModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ExamOrderCreate(WriteModel):
    ordered_at: AwareDatetime
    status: Literal["solicitado", "tomado", "informado", "cancelado", "desconocido"] = "desconocido"
    encounter_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=10000)
    document_id: UUID | None = None


class ExamResultCreate(WriteModel):
    analyte: str = Field(min_length=1, max_length=200)
    source_type: Literal["declarado", "documental", "extraído_no_revisado", "revisado", "disputado"]
    value: Decimal | None = None
    unit: str | None = Field(default=None, max_length=100)
    ref_range: str | None = Field(default=None, max_length=500)
    performed_at: date | None = None
    reported_at: date | None = None
    document_id: UUID | None = None
    status: Literal["recibido", "validado_por_usuario", "corregido", "desconocido"] = "recibido"


class ExamLinkCreate(WriteModel):
    order_id: UUID
    result_id: UUID


class MedicationOrderCreate(WriteModel):
    drug: str = Field(min_length=1, max_length=300)
    dose: str | None = Field(default=None, max_length=300)
    frequency: str | None = Field(default=None, max_length=300)
    start_date: date | None = None
    end_date: date | None = None
    source: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("El período no puede finalizar antes de iniciarse")
        return self


class MedicationAcquisitionCreate(WriteModel):
    medication_order_id: UUID | None = None
    acquired_at: date | None = None
    status: str = Field(min_length=1, max_length=100)


class MedicationUseCreate(WriteModel):
    medication_order_id: UUID | None = None
    period_start: date | None = None
    period_end: date | None = None
    state: Literal["no_iniciado", "en_curso", "finalizado", "no_consumido", "desconocido"]
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.period_start and self.period_end and self.period_start > self.period_end:
            raise ValueError("El período no puede finalizar antes de iniciarse")
        return self


class AllergyCreate(WriteModel):
    substance: str = Field(min_length=1, max_length=300)
    category: Literal[
        "medicamento", "alimento", "ambiental", "otra", "desconocida", "ninguna_conocida"
    ] = "desconocida"
    reaction: str | None = Field(default=None, max_length=1000)
    severity: Literal["leve", "moderada", "grave", "desconocida"] = "desconocida"
    status: Literal["activa", "resuelta", "descartada"] = "activa"
    noted_on: date | None = None
    source: Literal["declarado", "documental", "indicado_por_profesional"] = "declarado"
    document_id: UUID | None = None


class ImmunizationCreate(WriteModel):
    vaccine: str = Field(min_length=1, max_length=300)
    dose: str | None = Field(default=None, max_length=100)
    administered_on: date | None = None
    place: str | None = Field(default=None, max_length=300)
    lot: str | None = Field(default=None, max_length=100)
    source: Literal["declarado", "documental", "carnet"] = "declarado"
    document_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


def clinical_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/patients/{patient_id}")
    bearer = HTTPBearer(auto_error=False)
    resources = {
        "exam-orders": ("exam_order", "exam_orders"),
        "exam-results": ("exam_result", "exam_results"),
        "exam-links": ("exam_link", "order_result_links"),
        "medication-orders": ("medication_order", "medication_orders"),
        "medication-acquisitions": ("medication_acquisition", "medication_acquisitions"),
        "medication-uses": ("medication_use", "medication_uses"),
        "allergies": ("allergy", "allergies"),
        "immunizations": ("immunization", "immunizations"),
    }

    def audit(conn, subject, patient_id, resource, action, outcome, resource_id=None):
        insert_resource_audit(
            conn, subject=subject, patient_id=patient_id,
            resource_type=resources[resource][0], resource_id=resource_id, action=action, outcome=outcome,
        )

    def authorize(patient_id, credentials, resource, action, permission):
        subject = authenticate(credentials.credentials) if credentials else None
        access = lookup(subject, patient_id) if subject is not None else None
        if subject is None or access is None or not allows(
            subject, access.family_id, access.patient, permission, access.grants, datetime.now(UTC)
        ):
            outcome = ReadOutcome.UNAUTHENTICATED if subject is None else ReadOutcome.DENIED
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                audit(conn, subject, None, resource, action, outcome)
            if subject is None:
                raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
            raise HTTPException(404, "Expediente no encontrado")
        return subject, access.patient.id

    def create(patient_id, payload, credentials, resource):
        subject, owner = authorize(patient_id, credentials, resource, "create", Action.WRITE)
        values = payload.model_dump()
        if resource == "exam-links":
            values["linked_by"] = subject
        elif resource == "medication-uses":
            values["declared_by"] = subject
        elif resource in {"allergies", "immunizations"}:
            values["created_by"] = subject
        resource_id = uuid4()
        values.update(id=resource_id, patient_id=owner)
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(resources[resource][1]),
            sql.SQL(", ").join(map(sql.Identifier, values)),
            sql.SQL(", ").join(sql.Placeholder() for _ in values),
        )
        try:
            with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
                result = conn.execute(query, tuple(values.values())).fetchone()
                audit(conn, subject, owner, resource, "create", ReadOutcome.ALLOWED, resource_id)
        except (psycopg.errors.ForeignKeyViolation, psycopg.errors.UniqueViolation) as exc:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                audit(conn, subject, None, resource, "create", ReadOutcome.DENIED)
            status = 404 if isinstance(exc, psycopg.errors.ForeignKeyViolation) else 409
            raise HTTPException(status, "Referencia no disponible o relación existente") from None
        return result

    def list_entries(patient_id, resource, credentials, limit):
        subject, owner = authorize(patient_id, credentials, resource, "read", Action.READ)
        timestamp = "linked_at" if resource == "exam-links" else "created_at"
        query = sql.SQL("SELECT * FROM {} WHERE patient_id = %s ORDER BY {} DESC, id DESC LIMIT %s").format(
            sql.Identifier(resources[resource][1]), sql.Identifier(timestamp)
        )
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            result = conn.execute(query, (owner, limit)).fetchall()
            audit(conn, subject, owner, resource, "read", ReadOutcome.ALLOWED)
        return result

    @router.post("/exam-orders", status_code=201)
    def create_order(patient_id: str, payload: ExamOrderCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "exam-orders")

    @router.post("/exam-results", status_code=201)
    def create_result(patient_id: str, payload: ExamResultCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "exam-results")

    @router.post("/exam-links", status_code=201)
    def create_link(patient_id: str, payload: ExamLinkCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "exam-links")

    @router.delete("/exam-links/{link_id}", status_code=204)
    def delete_link(patient_id: str, link_id: UUID, credentials=Security(bearer)):
        from .exam_repository import unlink_result

        subject, owner = authorize(patient_id, credentials, "exam-links", "unlink", Action.WRITE)
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            changed = unlink_result(conn, owner, link_id, subject)
            if changed:
                audit(conn, subject, owner, "exam-links", "unlink", ReadOutcome.ALLOWED, link_id)
            else:
                audit(conn, subject, None, "exam-links", "unlink", ReadOutcome.DENIED)
        if not changed:
            raise HTTPException(404, "Vínculo no encontrado")

    @router.post("/medication-orders", status_code=201)
    def create_medication(patient_id: str, payload: MedicationOrderCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "medication-orders")

    @router.post("/medication-acquisitions", status_code=201)
    def create_acquisition(patient_id: str, payload: MedicationAcquisitionCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "medication-acquisitions")

    @router.post("/medication-uses", status_code=201)
    def create_use(patient_id: str, payload: MedicationUseCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "medication-uses")

    @router.post("/allergies", status_code=201)
    def create_allergy(patient_id: str, payload: AllergyCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "allergies")

    @router.post("/immunizations", status_code=201)
    def create_immunization(patient_id: str, payload: ImmunizationCreate, credentials=Security(bearer)):
        return create(patient_id, payload, credentials, "immunizations")

    @router.get("/allergies")
    def list_allergies(patient_id: str, credentials=Security(bearer), limit: int = Query(default=100, ge=1, le=200)):
        return list_entries(patient_id, "allergies", credentials, limit)

    @router.get("/immunizations")
    def list_immunizations(patient_id: str, credentials=Security(bearer), limit: int = Query(default=100, ge=1, le=200)):
        return list_entries(patient_id, "immunizations", credentials, limit)

    @router.get("/exam-orders")
    def list_orders(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "exam-orders", credentials, limit)

    @router.get("/exam-results")
    def list_results(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "exam-results", credentials, limit)

    @router.get("/exam-links")
    def list_links(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "exam-links", credentials, limit)

    @router.get("/medication-orders")
    def list_medications(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "medication-orders", credentials, limit)

    @router.get("/medication-acquisitions")
    def list_acquisitions(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "medication-acquisitions", credentials, limit)

    @router.get("/medication-uses")
    def list_uses(patient_id: str, credentials=Security(bearer), limit: int = Query(default=50, ge=1, le=100)):
        return list_entries(patient_id, "medication-uses", credentials, limit)

    return router
