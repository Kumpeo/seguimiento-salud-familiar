"""Persistencia de exámenes; la autorización y transacción pertenecen al llamador."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import psycopg


@dataclass(frozen=True)
class ExamOrder:
    id: UUID
    ordered_at: datetime
    status: str = "desconocido"
    encounter_id: UUID | None = None
    notes: str | None = None
    document_id: UUID | None = None


@dataclass(frozen=True)
class ExamResult:
    id: UUID
    analyte: str
    source_type: str
    value: Decimal | None = None
    unit: str | None = None
    ref_range: str | None = None
    performed_at: date | None = None
    reported_at: date | None = None
    document_id: UUID | None = None
    status: str = "recibido"


def insert_order(conn: psycopg.Connection, patient_id: str, order: ExamOrder) -> None:
    if order.ordered_at.utcoffset() is None:
        raise ValueError("ordered_at must include a timezone")
    conn.execute(
        """
        INSERT INTO exam_orders (id, patient_id, encounter_id, ordered_at, status, notes, document_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (order.id, patient_id, order.encounter_id, order.ordered_at, order.status, order.notes, order.document_id),
    )


def insert_result(conn: psycopg.Connection, patient_id: str, result: ExamResult) -> None:
    if result.value is not None and not result.value.is_finite():
        raise ValueError("value must be finite")
    conn.execute(
        """
        INSERT INTO exam_results (
            id, patient_id, performed_at, reported_at, analyte, value, unit, ref_range, document_id,
            source_type, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (result.id, patient_id, result.performed_at, result.reported_at, result.analyte,
         result.value, result.unit, result.ref_range, result.document_id, result.source_type, result.status),
    )


def link_result(
    conn: psycopg.Connection,
    patient_id: str,
    link_id: UUID,
    order_id: UUID,
    result_id: UUID,
    actor: str,
) -> None:
    conn.execute(
        """
        INSERT INTO order_result_links (id, patient_id, order_id, result_id, linked_by)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (link_id, patient_id, order_id, result_id, actor),
    )


def unlink_result(conn: psycopg.Connection, patient_id: str, link_id: UUID, actor: str) -> bool:
    return conn.execute(
        """
        UPDATE order_result_links
        SET revoked_at = clock_timestamp(), revoked_by = %s
        WHERE patient_id = %s AND id = %s AND revoked_at IS NULL
        """,
        (actor, patient_id, link_id),
    ).rowcount == 1
