"""Aplica el esquema del piloto en una transacción con bloqueo por base."""

from os import environ
from pathlib import Path

import psycopg


def migrate(dsn: str) -> None:
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(1364171209)")
        conn.execute("CREATE TABLE IF NOT EXISTS salud_schema_migrations (name text PRIMARY KEY)")
        applied = {row[0] for row in conn.execute("SELECT name FROM salud_schema_migrations")}
        for migration in sorted(Path(__file__).with_name("sql").glob("*.sql")):
            if migration.name not in applied:
                conn.execute(migration.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO salud_schema_migrations VALUES (%s)", (migration.name,))


if __name__ == "__main__":
    migrate(environ["SALUD_RECORDS_DSN"])
