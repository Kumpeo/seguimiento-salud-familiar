"""Consulta de acceso por expediente en PostgreSQL."""

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row

from .access_policy import Action, Grant, Patient
from .records import ReadOutcome, RecordAccess


def lookup_record(dsn: str, subject: str, patient_id: str) -> RecordAccess | None:
    with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5) as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.family_id, r.is_minor, r.owner_id,
                   g.scope, g.starts_at, g.expires_at, g.revoked
            FROM records AS r
            JOIN record_memberships AS m
              ON m.family_id = r.family_id AND m.account_id = %(subject)s
            LEFT JOIN record_grants AS g
              ON g.record_id = r.id AND g.account_id = m.account_id
            WHERE r.id = %(patient_id)s
            """,
            {"subject": subject, "patient_id": patient_id},
        ).fetchall()

    if not rows:
        return None
    record = rows[0]
    patient = Patient(record["id"], record["family_id"], record["is_minor"], record["owner_id"])
    grants = tuple(
        Grant(
            subject,
            patient_id,
            frozenset({Action(row["scope"])}),
            row["starts_at"],
            row["expires_at"],
            row["revoked"],
        )
        for row in rows
        if row["scope"] is not None
    )
    return RecordAccess(patient.family_id, patient, grants)


def audit_record_read(
    dsn: str, subject: str | None, patient_id: str | None, outcome: ReadOutcome
) -> None:
    try:
        with psycopg.connect(dsn, connect_timeout=5, options="-c statement_timeout=5000") as conn:
            conn.execute(
                "INSERT INTO record_read_audit (actor_subject, record_id, outcome) VALUES (%s, %s, %s)",
                (subject, patient_id, outcome.value),
            )
    except psycopg.Error as exc:
        raise HTTPException(503, "Auditoría temporalmente no disponible") from exc
