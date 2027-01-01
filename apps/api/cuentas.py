"""Tareas del operador: crear el hogar con sus dos adultos, cambiar contraseñas y quitar el código.

Uso dentro del contenedor (ver docs/servidor-macbook.md):

    python -m apps.api.cuentas hogar --familia familia-tapia
    python -m apps.api.cuentas clave --usuario jorge
    python -m apps.api.cuentas sin-codigo --usuario jorge

`hogar` pide los datos de cada adulto y las contraseñas sin mostrarlas. Cada adulto queda como
administrador, titular de su propio expediente y con todos los permisos sobre el del otro, para
que cualquiera de los dos pueda ingresar información. Los hijos se agregan desde la web y
ambos adultos quedan como representantes.
"""

import argparse
import re
from datetime import UTC, datetime
from getpass import getpass
from os import environ

import psycopg

from .accounts import create_user, disable_totp, reset_password
from .households import RECORD_ID, SCOPES

FOREVER = datetime(9999, 12, 31, tzinfo=UTC)


def record_id_for(username: str) -> str:
    candidate = "adulto-" + re.sub(r"[^a-z0-9-]+", "-", username.lower()).strip("-")
    if not re.fullmatch(RECORD_ID, candidate):
        raise ValueError(f"No se pudo derivar un identificador de expediente para {username}")
    return candidate


def setup_household(dsn: str, family: str, adults: list[tuple[str, str, str]]) -> dict[str, str]:
    """Crea hogar, cuentas, expedientes y permisos mutuos. Devuelve usuario -> identificador interno."""
    if not re.fullmatch(RECORD_ID, family):
        raise ValueError("--familia admite minúsculas, números y guiones (3 a 64 caracteres)")
    if not 1 <= len(adults) <= 2:
        raise ValueError("El hogar del MVP tiene uno o dos adultos")
    now = datetime.now(UTC)
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("LOCK TABLE record_families, record_memberships IN EXCLUSIVE MODE")
        if conn.execute("SELECT 1 FROM record_families WHERE id = %s", (family,)).fetchone():
            raise ValueError("El hogar ya existe")
        conn.execute("INSERT INTO record_families VALUES (%s)", (family,))
        subjects: dict[str, str] = {}
        records: dict[str, str] = {}
        for username, name, password in adults:
            subject = create_user(conn, username, name, password)
            record = record_id_for(username)
            if conn.execute("SELECT 1 FROM records WHERE id = %s", (record,)).fetchone():
                raise ValueError(f"El expediente {record} ya existe")
            conn.execute(
                "INSERT INTO record_memberships (family_id, account_id, role, display_name) "
                "VALUES (%s, %s, 'admin', %s)",
                (family, subject, name.strip()),
            )
            conn.execute(
                "INSERT INTO records (id, family_id, is_minor, owner_id, display_name) "
                "VALUES (%s, %s, false, %s, %s)",
                (record, family, subject, name.strip()),
            )
            subjects[username.strip().lower()] = subject
            records[subject] = record
        for owner, record in records.items():
            for other in subjects.values():
                if other == owner:
                    continue
                for scope in SCOPES:
                    conn.execute(
                        "INSERT INTO record_grants (record_id, account_id, scope, starts_at, expires_at, granted_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        (record, other, scope, now, FOREVER, owner),
                    )
            conn.execute(
                "INSERT INTO household_audit (actor_subject, family_id, record_id, action, target, outcome) "
                "VALUES (%s, %s, %s, 'create_record', 'alta inicial del hogar', 'allowed')",
                (owner, family, record),
            )
    return subjects


def _ask_password(label: str) -> str:
    while True:
        first = getpass(f"Contraseña para {label} (mínimo 12 caracteres): ")
        if getpass("Repítela: ") == first:
            return first
        print("No coinciden. Intenta de nuevo.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cuentas del hogar")
    commands = parser.add_subparsers(dest="command", required=True)
    home = commands.add_parser("hogar", help="Crea el hogar con uno o dos adultos")
    home.add_argument("--familia", required=True)
    password = commands.add_parser("clave", help="Fija una contraseña nueva y desbloquea la cuenta")
    password.add_argument("--usuario", required=True)
    no_code = commands.add_parser("sin-codigo", help="Quita el código de verificación (teléfono perdido)")
    no_code.add_argument("--usuario", required=True)
    args = parser.parse_args()
    dsn = environ["SALUD_RECORDS_DSN"]

    if args.command == "hogar":
        adults = []
        for position in ("primer", "segundo"):
            username = input(f"Usuario del {position} adulto (ej. jorge; vacío para omitir): ").strip().lower()
            if not username:
                break
            name = input(f"Nombre visible de {username}: ").strip()
            adults.append((username, name, _ask_password(username)))
        setup_household(dsn, args.familia, adults)
        print("Hogar creado. Entra a la app con tu usuario y contraseña.")
    elif args.command == "clave":
        new = _ask_password(args.usuario)
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            reset_password(conn, args.usuario, new)
        print("Contraseña cambiada; la cuenta quedó desbloqueada y sus sesiones cerradas.")
    else:
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            disable_totp(conn, args.usuario)
        print("Código de verificación desactivado. Vuelve a activarlo desde la app.")


if __name__ == "__main__":
    main()
