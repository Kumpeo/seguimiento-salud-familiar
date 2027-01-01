"""Genera un PDF temporal a partir de hechos registrados, sin inferencia clínica."""

from collections.abc import Callable
from datetime import UTC, datetime
from io import BytesIO
from typing import Literal
from uuid import UUID, uuid4
from xml.sax.saxutils import escape

import psycopg
from fastapi import APIRouter, HTTPException, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .access_policy import Action, allows
from .records import ReadOutcome, RecordAccess
from .resource_audit import insert_resource_audit


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["resumen", "especialidad", "completo"]
    specialty: str | None = Field(default=None, min_length=1, max_length=200)
    observation_types: list[str] = Field(default_factory=list, max_length=30)
    document_ids: list[UUID] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_specialty(self):
        if self.kind == "especialidad" and not (self.specialty and self.specialty.strip()):
            raise ValueError("Debe indicar una especialidad")
        if self.kind != "especialidad" and (self.specialty is not None or self.observation_types or self.document_ids):
            raise ValueError("Selección de antecedentes solo válida para el informe por especialidad")
        if any(not label.strip() or len(label) > 200 for label in self.observation_types):
            raise ValueError("Tipo de medición no válido")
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

    # Las alergias van primero en todos los informes: es lo que un equipo de salud necesita ver antes.
    allergies = conn.execute(
        "SELECT substance, category, reaction, severity, status, noted_on, source FROM allergies "
        "WHERE patient_id = %s AND status = 'activa' ORDER BY (severity = 'grave') DESC, substance, id",
        (patient_id,),
    ).fetchall()
    known_none = [row for row in allergies if row[1] == "ninguna_conocida"]
    real = [row for row in allergies if row[1] != "ninguna_conocida"]
    if real:
        lines = [
            f"{row[0]} ({row[1]}) · gravedad {row[3]}" + (f" · reacción: {row[2]}" if row[2] else "")
            + f" · {row[6]}" + (f" · desde {row[5].isoformat()}" if row[5] else "")
            for row in real
        ]
    elif known_none:
        lines = ["Sin alergias conocidas (declaración registrada)."]
    else:
        lines = ["No hay alergias registradas; esto no significa que no existan."]
    sections.append(("Alergias activas", lines))

    if request.kind == "resumen":
        sections.append(("Resumen de datos registrados", [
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
        if request.observation_types:
            collect(
                "Mediciones seleccionadas (no inferidas por especialidad)",
                "SELECT measured_at, type, value, unit, method, source_id FROM observations "
                "WHERE patient_id = %s AND type = ANY(%s) ORDER BY measured_at, id LIMIT %s",
                (request.observation_types,),
            )
        if request.document_ids:
            collect(
                "Documentos seleccionados (referencias)",
                "SELECT id, document_date, mime, source, verification FROM documents "
                "WHERE patient_id = %s AND id = ANY(%s) ORDER BY document_date NULLS LAST, id LIMIT %s",
                (request.document_ids,),
            )
        sections.append(("Nota de completitud", [
            "Las mediciones y documentos solo se incluyen mediante selección explícita. "
            "Los exámenes y medicamentos sin clasificación no se atribuyen a esta especialidad.",
            "No reemplaza la historia clínica institucional. Campos ausentes no equivalen a resultados normales.",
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

    if request.kind in {"resumen", "completo"}:
        collect(
            "Vacunas registradas",
            "SELECT administered_on, vaccine, dose, place, lot, source FROM immunizations "
            "WHERE patient_id = %s ORDER BY administered_on NULLS LAST, id LIMIT %s",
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
        if request.kind == "completo":
            collect(
                "Adquisiciones declaradas (no prueban consumo)",
                "SELECT o.drug, a.acquired_at, a.status FROM medication_acquisitions a "
                "LEFT JOIN medication_orders o ON o.patient_id = a.patient_id AND o.id = a.medication_order_id "
                "WHERE a.patient_id = %s ORDER BY a.acquired_at NULLS LAST, a.id LIMIT %s",
            )
        collect(
            "Uso declarado de medicamentos",
            "SELECT o.drug, u.period_start, u.period_end, u.state FROM medication_uses u "
            "LEFT JOIN medication_orders o ON o.patient_id = u.patient_id AND o.id = u.medication_order_id "
            "WHERE u.patient_id = %s ORDER BY u.period_start NULLS LAST, u.id LIMIT %s",
        )
    sections.append(("Completitud", [
        "No reemplaza la historia clínica institucional. Campos ausentes no equivalen a resultados normales.",
        "Hospitalizaciones, intervenciones y síntomas aún no tienen módulo propio.",
    ]))
    return sections


def _render_summary(patient_id: str, sections, generated_at: datetime) -> bytes:
    """Una página ejecutiva; señala explícitamente los datos que no caben."""
    buffer = BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    width, height = A4
    left = 36
    usable_width = width - 2 * left
    y = height - 42
    shortened = False

    def line(text, size=10, bold=False):
        nonlocal y, shortened
        font = "Helvetica-Bold" if bold else "Helvetica"
        text = " ".join(str(text).split())
        if stringWidth(text, font, size) > usable_width:
            text = text[: min(len(text), 240)]
            while text and stringWidth(text + "...", font, size) > usable_width:
                text = text[:-1]
            text += "..."
            shortened = True
        page.setFont(font, size)
        page.drawString(left, y, text)
        y -= size + 5

    page.setTitle("Resumen de salud")
    line("Seguimiento de Salud Familiar", 17, True)
    line("Resumen ejecutivo · versión 1", 13, True)
    line(f"Expediente: {patient_id}")
    line(f"Generado: {generated_at.isoformat()}")
    line("Información registrada por usuarios; sin revisión médica implícita.")
    for title, lines in sections:
        if y < 100:
            shortened = True
            break
        line(title, 11, True)
        for item in lines:
            if y < 100:
                shortened = True
                break
            line(item)
    y = 65
    if shortened:
        line("Resumen abreviado: puede haber más registros. Consulte el informe completo.", 9, True)
    line("Fechas y fuentes disponibles según cada registro; faltantes no equivalen a normalidad.", 9)
    line("No reemplaza la historia clínica institucional.", 9)
    page.showPage()
    page.save()
    return buffer.getvalue()


def render_report(patient_id: str, request: ReportRequest, sections, generated_at: datetime) -> bytes:
    if request.kind == "resumen":
        return _render_summary(patient_id, sections, generated_at)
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
