"""Alta inicial del hogar: crea la familia, su primera cuenta administradora y su expediente.

Uso (operador, una sola vez por hogar):

    python -m apps.api.bootstrap_household --family familia-tapia \
        --admin-subject <ID de Keycloak> --admin-name "Nombre" --record-id adulto-1

Después, la cuenta administradora agrega integrantes, expedientes y permisos desde la web.
"""

import argparse
import re
from os import environ

import psycopg

from .households import RECORD_ID


def bootstrap(dsn: str, family: str, admin_subject: str, admin_name: str, record_id: str) -> None:
    for value, name in ((family, "--family"), (record_id, "--record-id")):
        if not re.fullmatch(RECORD_ID, value):
            raise ValueError(f"{name} admite minúsculas, números y guiones (3 a 64 caracteres)")
    if not admin_subject.strip() or not admin_name.strip():
        raise ValueError("Se requieren la cuenta y el nombre de quien administra")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("LOCK TABLE record_families, record_memberships IN EXCLUSIVE MODE")
        if conn.execute("SELECT 1 FROM record_families WHERE id = %s", (family,)).fetchone():
            raise ValueError("El hogar ya existe")
        if conn.execute("SELECT 1 FROM record_memberships WHERE account_id = %s", (admin_subject,)).fetchone():
            raise ValueError("La cuenta ya pertenece a un hogar")
        if conn.execute("SELECT 1 FROM records WHERE id = %s", (record_id,)).fetchone():
            raise ValueError("El identificador de expediente ya existe")
        conn.execute("INSERT INTO record_families VALUES (%s)", (family,))
        conn.execute("INSERT INTO record_accounts VALUES (%s) ON CONFLICT DO NOTHING", (admin_subject,))
        conn.execute(
            "INSERT INTO record_memberships (family_id, account_id, role, display_name) VALUES (%s, %s, 'admin', %s)",
            (family, admin_subject, admin_name.strip()),
        )
        conn.execute(
            "INSERT INTO records (id, family_id, is_minor, owner_id, display_name) VALUES (%s, %s, false, %s, %s)",
            (record_id, family, admin_subject, admin_name.strip()),
        )
        conn.execute(
            """
            INSERT INTO household_audit (actor_subject, family_id, record_id, action, target, outcome)
            VALUES (%s, %s, %s, 'create_record', 'alta inicial del hogar', 'allowed')
            """,
            (admin_subject, family, record_id),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Alta inicial del hogar")
    parser.add_argument("--family", required=True)
    parser.add_argument("--admin-subject", required=True, help="ID de usuario de Keycloak")
    parser.add_argument("--admin-name", required=True)
    parser.add_argument("--record-id", required=True)
    args = parser.parse_args()
    bootstrap(environ["SALUD_RECORDS_DSN"], args.family, args.admin_subject, args.admin_name, args.record_id)
    print("Hogar creado. Inicia sesión con la cuenta administradora para continuar.")


if __name__ == "__main__":
    main()
