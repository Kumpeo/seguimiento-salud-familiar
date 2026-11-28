"""Carga inicial exclusiva de la base local desechable del piloto."""

from datetime import UTC, datetime, timedelta
from os import environ
from uuid import UUID

import psycopg

from apps.api.migrate_records import migrate


def seed_local(dsn: str, first: str, second: str) -> None:
    if not first or not second or first == second:
        raise ValueError("Se requieren dos identificadores OIDC ficticios distintos")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        if conn.info.host not in ("127.0.0.1", "localhost") or conn.info.dbname != "salud_pilot_local":
            raise ValueError("Solo se admite la base local desechable salud_pilot_local")
    migrate(dsn)
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("LOCK TABLE record_accounts, records IN EXCLUSIVE MODE")
        if conn.execute("SELECT EXISTS(SELECT 1 FROM records)").fetchone()[0]:
            raise ValueError("La base ya contiene expedientes; no se modifica")
        now = datetime.now(UTC)
        for label, subject in (("a", first), ("b", second)):
            family = f"familia-ficticia-{label}"
            adult = f"adulto-ficticio-{label}"
            minor = f"menor-ficticio-{label}"
            conn.execute("INSERT INTO record_accounts VALUES (%s)", (subject,))
            conn.execute("INSERT INTO record_families VALUES (%s)", (family,))
            conn.execute("INSERT INTO record_memberships VALUES (%s, %s)", (family, subject))
            conn.execute("INSERT INTO records VALUES (%s, %s, false, %s)", (adult, family, subject))
            conn.execute("INSERT INTO records VALUES (%s, %s, true, NULL)", (minor, family))
            for scope in ("read", "write", "document", "report"):
                conn.execute(
                    "INSERT INTO record_grants VALUES (%s, %s, %s, %s, %s, false)",
                    (minor, subject, scope, now - timedelta(minutes=1), now + timedelta(days=30)),
                )
            for patient in (adult, minor):
                conn.execute(
                    "INSERT INTO encounters (id, patient_id, occurred_at, specialty, practitioner, notes) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (UUID(int=1 + (label == "b") * 2 + (patient == minor)),
                     patient, now, "Especialidad ficticia", None, "Encuentro ficticio de prueba"),
                )


if __name__ == "__main__":
    seed_local(
        environ["SALUD_RECORDS_DSN"],
        environ["SALUD_LOCAL_SUBJECT_A"],
        environ["SALUD_LOCAL_SUBJECT_B"],
    )
    print("Cuatro expedientes ficticios y encuentros de ejemplo creados.")
