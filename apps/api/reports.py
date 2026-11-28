"""Genera un PDF temporal a partir de hechos registrados, sin inferencia clínica."""

from collections.abc import Callable
from datetime import UTC, datetime
from io import BytesIO
from typing import Literal
from uuid import uuid4
from xml.sax.saxutils import escape

import psycopg
from fastapi import APIRouter, HTTPException, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .access_policy import Action, allows
from .records import ReadOutcome, RecordAccess
from .resource_audit import insert_resource_audit


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["resumen", "especialidad", "completo"]
    specialty: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_specialty(self):
        if self.kind == "especialidad" and not (self.specialty and self.specialty.strip()):
            raise ValueError("Debe indicar una especialidad")
        if self.kind != "especialidad" and self.specialty is not None:
            raise ValueError("Especialidad solo válida para el informe por especialidad")
        return self


def _value(value) -> str:
    return "Sin registro" if value is None or value == "" else str(value)


def _row(values) -> str:
    return " | ".join(_value(value) for value in values)


def report_sections(conn: psycopg.Connection, patient_id: str, request: ReportRequest):
    """Las consultas están acotadas al expediente ya autorizado."""
    sections = []
    limit = 10 if request.kind == "resumen" else 1000

    def collect(title, query, params=()):
        # Límite declarado en el informe, sin presentar una muestra como historial completo.
        rows = conn.execute(query, (patient_id, *params, limit + 1)).fetchall()
        lines = [_row(row) for row in rows[:limit]] or ["Sin registro en este conjunto"]
        if len(rows) > limit:
            lines.append(f"Listado limitado a {limit} registros; existen más registros.")
        sections.append((title, lines))

    if request.kind == "resumen":
        sections.append(("Resumen de datos registrados", [
            "Alergias y problemas: módulo de antecedentes pendiente de integración; estado desconocido.",
            "Los estados de medicamentos son declaraciones, no estimaciones de adherencia.",
        ]))

    encounter_fields = "occurred_at, specialty, practitioner"
    if request.kind != "resumen":
        encounter_fields += ", notes"
    if request.kind == "especialidad":
        collect(
            "Encuentros de la especialidad (registro del usuario)",
            f"SELECT {encounter_fields} FROM encounters WHERE patient_id = %s "
            "AND specialty = %s ORDER BY occurred_at, id LIMIT %s",
            (request.specialty,),
        )
        sections.append(("Nota de completitud", [
            "Las mediciones, documentos, exámenes y medicamentos sin clasificación explícita "
            "por especialidad no se atribuyen a esta especialidad.",
        ]))
        return sections

    collect(
        "Encuentros (registro del usuario)",
        f"SELECT {encounter_fields} FROM encounters WHERE patient_id = %s ORDER BY occurred_at, id LIMIT %s",
    )
    if request.kind == "completo":
        collect(
            "Mediciones (registro del usuario; referencia documental si existe)",
            "SELECT measured_at, type, value, unit, method, source_id FROM observations "
            "WHERE patient_id = %s ORDER BY measured_at, id LIMIT %s",
        )
        collect(
            "Resultados de exámenes (tipo de fuente y estado registrados)",
            "SELECT performed_at, reported_at, analyte, value, unit, ref_range, source_type, status, document_id "
            "FROM exam_results WHERE patient_id = %s ORDER BY performed_at NULLS LAST, id LIMIT %s",
        )
        collect(
            "Órdenes de exámenes",
            "SELECT ordered_at, status, notes, document_id FROM exam_orders "
            "WHERE patient_id = %s ORDER BY ordered_at, id LIMIT %s",
        )
        collect(
            "Documentos referenciados (ID, fecha, tipo, origen y verificación)",
            "SELECT id, document_date, mime, source, verification FROM documents "
            "WHERE patient_id = %s ORDER BY document_date NULLS LAST, id LIMIT %s",
        )

    medication_available = conn.execute("SELECT to_regclass('medication_orders')").fetchone()[0]
    if medication_available is None:
        sections.append(("Medicamentos", ["Módulo pendiente de integración; estado desconocido."]))
    else:
        collect(
            "Indicaciones de medicamentos (no prueban consumo)",
            "SELECT drug, dose, frequency, start_date, end_date, source FROM medication_orders "
            "WHERE patient_id = %s ORDER BY start_date NULLS LAST, id LIMIT %s",
        )
        collect(
            "Uso declarado de medicamentos",
            "SELECT o.drug, u.period_start, u.period_end, u.state FROM medication_uses u "
            "JOIN medication_orders o ON o.patient_id = u.patient_id AND o.id = u.medication_order_id "
            "WHERE u.patient_id = %s ORDER BY u.period_start NULLS LAST, u.id LIMIT %s",
        )
    sections.append(("Completitud", [
        "No reemplaza la historia clínica institucional. Campos ausentes no equivalen a resultados normales.",
        "No se ha integrado todavía la selección de antecedentes ni la cronología clínica heterogénea completa.",
    ]))
    return sections


def render_report(patient_id: str, request: ReportRequest, sections, generated_at: datetime) -> bytes:
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    story = []

    def paragraph(value, style="BodyText"):
        clean = "".join(c for c in str(value) if c in "\n\r\t" or ord(c) >= 32)
        story.append(Paragraph(escape(clean), styles[style]))

    paragraph("Seguimiento de Salud Familiar", "Title")
    paragraph(f"Informe {request.kind} · versión 1", "Heading1")
    paragraph(f"Expediente: {patient_id}")
    paragraph(f"Generado: {generated_at.isoformat()}")
    paragraph("Información registrada por usuarios o vinculada a documentos. Sin revisión médica implícita.")
    if request.specialty:
        paragraph(f"Especialidad: {request.specialty}")
    paragraph("Contenido e intervalos: fechas y fuentes indicadas en cada sección.")
    paragraph("Índice: " + "; ".join(title for title, _ in sections))
    for title, lines in sections:
        story.append(Spacer(1, 8))
        paragraph(title, "Heading2")
        for line in lines:
            paragraph(line)
    SimpleDocTemplate(buffer, pagesize=A4, title="Informe de salud", author="Seguimiento de Salud Familiar").build(story)
    return buffer.getvalue()


def report_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    @router.post("/api/v1/expedientes/{patient_id}/informes", response_class=Response)
    def create_report(
        patient_id: str,
        payload: ReportRequest,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ) -> Response:
        subject = authenticate(credentials.credentials) if credentials else None
        access = lookup(subject, patient_id) if subject is not None else None
        if subject is None or access is None or not allows(
            subject, access.family_id, access.patient, Action.REPORT, access.grants, datetime.now(UTC)
        ):
            outcome = ReadOutcome.UNAUTHENTICATED if subject is None else ReadOutcome.DENIED
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_resource_audit(
                    conn, subject=subject, patient_id=None, resource_type="report",
                    resource_id=None, action="create", outcome=outcome,
                )
            if subject is None:
                raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
            raise HTTPException(404, "Expediente no encontrado")

        report_id = uuid4()
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            sections = report_sections(conn, access.patient.id, payload)
            pdf = render_report(access.patient.id, payload, sections, datetime.now(UTC))
            insert_resource_audit(
                conn, subject=subject, patient_id=access.patient.id, resource_type="report",
                resource_id=report_id, action="create", outcome=ReadOutcome.ALLOWED,
            )
        return Response(
            pdf, media_type="application/pdf",
            headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="informe-{report_id}.pdf"'},
        )

    return router
