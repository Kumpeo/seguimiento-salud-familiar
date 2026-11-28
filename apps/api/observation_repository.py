"""Persistencia de mediciones de un expediente previamente autorizado."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

import psycopg
from psycopg.rows import class_row


@dataclass(frozen=True)
class Observation:
    id: UUID
    type: str
    value: Decimal
    unit: str
    measured_at: datetime
    method: str | None = None
    source_id: UUID | None = None


def insert_observation(
    conn: psycopg.Connection, patient_id: str, observation: Observation
) -> None:
    """Usa la transacción del llamador para incluir auditoría."""
    if observation.measured_at.utcoffset() is None:
        raise ValueError("measured_at must include a timezone")
    if not observation.value.is_finite():
        raise ValueError("value must be finite")
    conn.execute(
        """
        INSERT INTO observations (id, patient_id, type, value, unit, measured_at, method, source_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            observation.id, patient_id, observation.type, observation.value, observation.unit,
            observation.measured_at, observation.method, observation.source_id,
        ),
    )


def list_observations(
    dsn: str, patient_id: str, *, type: str, unit: str, limit: int = 500
) -> list[Observation]:
    """Recupera una sola serie por tipo y unidad exacta, en orden cronológico."""
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    with psycopg.connect(dsn, connect_timeout=5, row_factory=class_row(Observation)) as conn:
        return conn.execute(
            """
            SELECT id, type, value, unit, measured_at, method, source_id
            FROM (
                SELECT id, type, value, unit, measured_at, method, source_id
                FROM observations
                WHERE patient_id = %s AND type = %s AND unit = %s
                ORDER BY measured_at DESC, id DESC
                LIMIT %s
            ) AS recent
            ORDER BY measured_at, id
            """,
            (patient_id, type, unit, limit),
        ).fetchall()
