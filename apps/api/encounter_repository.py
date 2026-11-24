"""Consulta de encuentros para un expediente previamente autorizado."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import psycopg
from psycopg.rows import class_row


@dataclass(frozen=True)
class Encounter:
    id: UUID
    occurred_at: datetime
    specialty: str | None
    practitioner: str | None
    notes: str | None


def list_encounters(dsn: str, patient_id: str, *, limit: int = 50) -> list[Encounter]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    with psycopg.connect(dsn, connect_timeout=5, row_factory=class_row(Encounter)) as conn:
        return conn.execute(
            """
            SELECT id, occurred_at, specialty, practitioner, notes
            FROM encounters
            WHERE patient_id = %s
            ORDER BY occurred_at DESC, id DESC
            LIMIT %s
            """,
            (patient_id, limit),
        ).fetchall()
