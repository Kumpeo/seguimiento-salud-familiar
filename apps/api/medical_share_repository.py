"""Persistencia de invitaciones médicas para el piloto exclusivamente sintético."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

import psycopg
from psycopg.rows import class_row

from .encounter_repository import Encounter


def audit_share(
    conn: psycopg.Connection,
    action: str,
    actor: str | None,
    *,
    patient_id: str | None = None,
    share_id: UUID | None = None,
) -> None:
    outcome = "allowed" if share_id is not None else "denied" if actor else "unauthenticated"
    conn.execute(
        """
        INSERT INTO medical_share_audit (actor_subject, patient_id, share_id, action, outcome)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (actor, patient_id, share_id, action, outcome),
    )


def create_share(
    conn: psycopg.Connection,
    patient_id: str,
    actor: str,
    share_id: UUID,
    email: str,
    expires_at: datetime,
    encounter_ids: Collection[UUID],
) -> None:
    """El llamador debe verificar SHARE. La invitación se crea pendiente."""
    if not encounter_ids or len(encounter_ids) > 100:
        raise ValueError("Seleccione entre 1 y 100 encuentros")
    if expires_at.utcoffset() is None:
        raise ValueError("expires_at debe incluir zona horaria")
    conn.execute(
        """
        INSERT INTO medical_shares (id, patient_id, created_by, recipient_email, expires_at)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (share_id, patient_id, actor, email.strip().lower(), expires_at),
    )
    for encounter_id in set(encounter_ids):
        conn.execute(
            """
            INSERT INTO medical_share_encounters (patient_id, share_id, encounter_id)
            VALUES (%s, %s, %s)
            """,
            (patient_id, share_id, encounter_id),
        )
    audit_share(conn, "create", actor, patient_id=patient_id, share_id=share_id)


def activate_share(
    conn: psycopg.Connection,
    share_id: UUID,
    verified_subject: str,
    verified_email: str,
) -> bool:
    """Recibe exclusivamente identidad y correo comprobados por un proveedor de confianza."""
    row = conn.execute(
        """
        UPDATE medical_shares
        SET recipient_subject = %s, activated_at = clock_timestamp()
        WHERE id = %s AND recipient_email = %s AND recipient_subject IS NULL
          AND revoked_at IS NULL AND expires_at > clock_timestamp()
        RETURNING patient_id
        """,
        (verified_subject, share_id, verified_email.strip().lower()),
    ).fetchone()
    if row is None:
        audit_share(conn, "activate", verified_subject)
        return False
    audit_share(conn, "activate", verified_subject, patient_id=row[0], share_id=share_id)
    return True


def revoke_share(conn: psycopg.Connection, patient_id: str, share_id: UUID, actor: str) -> bool:
    """El llamador debe verificar SHARE para el expediente."""
    row = conn.execute(
        """
        UPDATE medical_shares
        SET revoked_at = clock_timestamp(), revoked_by = %s
        WHERE patient_id = %s AND id = %s AND revoked_at IS NULL
        RETURNING id
        """,
        (actor, patient_id, share_id),
    ).fetchone()
    if row is None:
        audit_share(conn, "revoke", actor)
        return False
    audit_share(conn, "revoke", actor, patient_id=patient_id, share_id=share_id)
    return True


def read_shared_encounters(
    conn: psycopg.Connection, share_id: UUID, actor: str
) -> list[Encounter] | None:
    """Comprueba la invitación nominal y su vigencia en cada consulta."""
    row = conn.execute(
        """
        SELECT patient_id FROM medical_shares
        WHERE id = %s AND recipient_subject = %s AND activated_at IS NOT NULL
          AND revoked_at IS NULL AND expires_at > clock_timestamp()
        FOR SHARE
        """,
        (share_id, actor),
    ).fetchone()
    if row is None:
        audit_share(conn, "read", actor)
        return None
    patient_id = row[0]
    with conn.cursor(row_factory=class_row(Encounter)) as cursor:
        encounters = cursor.execute(
            """
            SELECT e.id, e.occurred_at, e.specialty, e.practitioner, e.notes
            FROM medical_share_encounters AS selected
            JOIN encounters AS e ON e.patient_id = selected.patient_id AND e.id = selected.encounter_id
            WHERE selected.share_id = %s AND selected.patient_id = %s
            ORDER BY e.occurred_at DESC, e.id DESC
            """,
            (share_id, patient_id),
        ).fetchall()
    audit_share(conn, "read", actor, patient_id=patient_id, share_id=share_id)
    return encounters
