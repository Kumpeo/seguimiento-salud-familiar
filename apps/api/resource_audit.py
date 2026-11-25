"""Persistencia de eventos de auditoría de los recursos de F2."""

from uuid import UUID

import psycopg

from .records import ReadOutcome


def insert_resource_audit(
    conn: psycopg.Connection,
    *,
    subject: str | None,
    patient_id: str | None,
    resource_type: str,
    resource_id: UUID | None,
    action: str,
    outcome: ReadOutcome,
) -> None:
    """La transacción pertenece al llamador, incluida cualquier escritura clínica."""
    conn.execute(
        """
        INSERT INTO resource_audit
            (actor_subject, record_id, resource_type, resource_id, action, outcome)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (subject, patient_id, resource_type, resource_id, action, outcome.value),
    )
