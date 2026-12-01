"""Carga inicial de expedientes ficticios para bases dedicadas del piloto."""

from datetime import UTC, datetime, timedelta
from os import environ
from sys import argv
from uuid import UUID

from psycopg.conninfo import conninfo_to_dict

import psycopg

from apps.api.migrate_records import migrate


def seed_local(dsn: str, first: str, second: str) -> None:
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        if conn.info.host not in ("127.0.0.1", "localhost") or conn.info.dbname != "salud_pilot_local":
            raise ValueError("Solo se admite la base local desechable salud_pilot_local")
    seed_synthetic(dsn, first, second)


def seed_neon(dsn: str, first: str, second: str, expected_host: str) -> None:
    options = conninfo_to_dict(dsn)
    if (
        not expected_host.endswith(".neon.tech")
        or "," in expected_host
        or options.get("host") != expected_host
        or options.get("hostaddr")
        or options.get("service")
        or options.get("dbname") != "salud_pilot_synthetic"
        or options.get("sslmode") != "verify-full"
    ):
        raise ValueError("Se requiere el endpoint Neon explícito, TLS verificado y la base salud_pilot_synthetic")
    seed_synthetic(dsn, first, second)


def seed_synthetic(dsn: str, first: str, second: str) -> None:
    if not first or not second or first == second:
        raise ValueError("Se requieren dos identificadores OIDC ficticios distintos")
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
    if argv[1:] == ["--neon"]:
        seed_neon(
            environ["SALUD_RECORDS_DSN"],
            environ["SALUD_LOCAL_SUBJECT_A"],
            environ["SALUD_LOCAL_SUBJECT_B"],
            environ["SALUD_SYNTHETIC_NEON_HOST"],
        )
    elif not argv[1:]:
        seed_local(
            environ["SALUD_RECORDS_DSN"],
            environ["SALUD_LOCAL_SUBJECT_A"],
            environ["SALUD_LOCAL_SUBJECT_B"],
        )
    else:
        raise SystemExit("Uso: python -m infra.local.seed [--neon]")
    print("Cuatro expedientes ficticios y encuentros de ejemplo creados.")
