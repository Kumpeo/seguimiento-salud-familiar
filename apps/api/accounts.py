"""Ingreso propio del MVP: usuario y contraseña (argon2), sesión de 12 horas y TOTP opcional.

Reemplaza al proveedor OIDC. El resto de la API sigue recibiendo un token Bearer y obtiene
el identificador interno de la cuenta con `SessionAuthenticator`.
"""

import base64
import hmac
import re
import secrets
import struct
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha1, sha256
from urllib.parse import quote
from uuid import uuid4

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, HTTPException, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

SESSION_HOURS = 12
MAX_FAILURES = 10
LOCK_MINUTES = 15
MIN_PASSWORD = 12
TOTP_ISSUER = "Salud Familiar"
USERNAME = r"^[a-z0-9._-]{3,32}$"

hasher = PasswordHasher()
# Se verifica contra este resumen cuando el usuario no existe, para no delatarlo por el tiempo.
_DUMMY_HASH = hasher.hash(secrets.token_urlsafe(16))


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


# --- TOTP (RFC 6238, SHA-1, 6 dígitos, pasos de 30 segundos) ---------------------------------

def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp_code(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", step), sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def verify_totp(secret: str, code: str | None, now: datetime, last_step: int | None = None) -> int | None:
    """Devuelve el paso aceptado (tolera ±30 s) o None. Un código ya usado no vale de nuevo."""
    code = (code or "").replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None
    current = int(now.timestamp()) // 30
    for step in (current - 1, current, current + 1):
        if (last_step is None or step > last_step) and hmac.compare_digest(totp_code(secret, step), code):
            return step
    return None


def totp_uri(secret: str, username: str) -> str:
    label = quote(f"{TOTP_ISSUER}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(TOTP_ISSUER)}&digits=6&period=30"


# --- Cuentas -----------------------------------------------------------------------------------

def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD or len(password) > 128:
        raise ValueError(f"La contraseña debe tener entre {MIN_PASSWORD} y 128 caracteres")


def create_user(conn, username: str, display_name: str, password: str) -> str:
    """Crea la cuenta y devuelve su identificador interno. Usa la transacción del llamador."""
    username = username.strip().lower()
    if not re.fullmatch(USERNAME, username):
        raise ValueError("El usuario admite minúsculas, números, punto, guion y guion bajo (3 a 32)")
    if not display_name.strip():
        raise ValueError("Falta el nombre visible")
    check_password_rules(password)
    if conn.execute("SELECT 1 FROM app_users WHERE username = %s", (username,)).fetchone():
        raise ValueError("Ese usuario ya existe")
    subject = str(uuid4())
    conn.execute("INSERT INTO record_accounts VALUES (%s)", (subject,))
    conn.execute(
        "INSERT INTO app_users (subject, username, display_name, password_hash) VALUES (%s, %s, %s, %s)",
        (subject, username, display_name.strip(), hasher.hash(password)),
    )
    return subject


def reset_password(conn, username: str, password: str) -> None:
    """Uso del operador: fija una contraseña nueva, desbloquea y cierra todas las sesiones."""
    check_password_rules(password)
    row = conn.execute(
        """
        UPDATE app_users SET password_hash = %s, failed_attempts = 0, locked_until = NULL,
            password_changed_at = clock_timestamp()
        WHERE username = %s RETURNING subject
        """,
        (hasher.hash(password), username.strip().lower()),
    ).fetchone()
    if row is None:
        raise ValueError("Usuario inexistente")
    conn.execute("DELETE FROM app_sessions WHERE subject = %s", (row[0],))


def disable_totp(conn, username: str) -> None:
    """Uso del operador si se pierde el teléfono con el código."""
    if conn.execute(
        "UPDATE app_users SET totp_secret = NULL, totp_pending = NULL, totp_last_step = NULL "
        "WHERE username = %s RETURNING 1",
        (username.strip().lower(),),
    ).fetchone() is None:
        raise ValueError("Usuario inexistente")


class SessionAuthenticator:
    """Convierte el token Bearer en el identificador interno de la cuenta, si la sesión sigue vigente."""

    def __init__(self, dsn: str):
        self.dsn = dsn

    def __call__(self, token: str) -> str | None:
        if not token or len(token) > 200:
            return None
        with psycopg.connect(self.dsn, connect_timeout=5) as conn:
            row = conn.execute(
                "SELECT subject FROM app_sessions WHERE token_sha256 = %s AND expires_at > clock_timestamp()",
                (_digest(token),),
            ).fetchone()
        return row[0] if row else None


# --- API ---------------------------------------------------------------------------------------

class LoginInput(BaseModel):
    usuario: str = Field(min_length=1, max_length=64)
    clave: str = Field(min_length=1, max_length=256)
    codigo: str | None = Field(default=None, max_length=12)


class SessionView(BaseModel):
    usuario: str
    nombre: str
    totp: bool
    expira_en: datetime
    token: str | None = None


class PasswordChange(BaseModel):
    actual: str = Field(min_length=1, max_length=256)
    nueva: str = Field(min_length=MIN_PASSWORD, max_length=128)


class TotpSetup(BaseModel):
    secreto: str
    uri: str


class TotpCode(BaseModel):
    codigo: str = Field(min_length=6, max_length=12)


class TotpDisable(BaseModel):
    clave: str = Field(min_length=1, max_length=256)
    codigo: str = Field(min_length=6, max_length=12)


def _verify_password(stored: str, password: str) -> bool:
    try:
        return hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def accounts_router(dsn: str, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def connect():
        return psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row)

    def audit(conn, username: str, outcome: str) -> None:
        conn.execute("INSERT INTO app_login_audit (username, outcome) VALUES (%s, %s)", (username[:64], outcome))

    def current(conn, credentials: HTTPAuthorizationCredentials | None) -> tuple[dict, dict]:
        token = credentials.credentials if credentials else ""
        row = conn.execute(
            """
            SELECT s.token_sha256, s.expires_at, u.* FROM app_sessions s
            JOIN app_users u USING (subject)
            WHERE s.token_sha256 = %s AND s.expires_at > %s
            """,
            (_digest(token), now()),
        ).fetchone() if token else None
        if row is None:
            raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
        return row, {"token_sha256": row["token_sha256"], "expires_at": row["expires_at"]}

    def view(user: dict, expires_at: datetime, token: str | None = None) -> SessionView:
        return SessionView(
            usuario=user["username"], nombre=user["display_name"], totp=user["totp_secret"] is not None,
            expira_en=expires_at, token=token,
        )

    @router.post("/api/v1/sesion", response_model=SessionView, response_model_exclude_none=True)
    def login(payload: LoginInput, response: Response) -> SessionView:
        response.headers["Cache-Control"] = "no-store"
        username = payload.usuario.strip().lower()
        moment = now()
        with connect() as conn:
            user = conn.execute(
                "SELECT * FROM app_users WHERE username = %s FOR UPDATE", (username,)
            ).fetchone()
            if user is None:
                _verify_password(_DUMMY_HASH, payload.clave)
                audit(conn, username, "unknown_user")
                conn.commit()
                raise HTTPException(401, "Usuario o contraseña incorrectos")
            if user["locked_until"] is not None and user["locked_until"] > moment:
                audit(conn, username, "locked")
                conn.commit()
                raise HTTPException(429, "Cuenta bloqueada por intentos fallidos. Espera 15 minutos.")

            outcome = None
            step = None
            if not _verify_password(user["password_hash"], payload.clave):
                outcome = "bad_password"
            elif user["totp_secret"]:
                if not payload.codigo:
                    outcome = "code_required"
                else:
                    step = verify_totp(user["totp_secret"], payload.codigo, moment, user["totp_last_step"])
                    if step is None:
                        outcome = "bad_code"
            if outcome is not None:
                failures = user["failed_attempts"] + 1
                locked = moment + timedelta(minutes=LOCK_MINUTES) if failures >= MAX_FAILURES else None
                conn.execute(
                    "UPDATE app_users SET failed_attempts = %s, locked_until = %s WHERE subject = %s",
                    (0 if locked else failures, locked, user["subject"]),
                )
                audit(conn, username, outcome)
                conn.commit()
                if outcome == "code_required":
                    raise HTTPException(401, "Falta el código de verificación")
                if outcome == "bad_code":
                    raise HTTPException(401, "Código de verificación incorrecto")
                raise HTTPException(401, "Usuario o contraseña incorrectos")

            new_hash = hasher.hash(payload.clave) if hasher.check_needs_rehash(user["password_hash"]) else None
            conn.execute(
                """
                UPDATE app_users SET failed_attempts = 0, locked_until = NULL,
                    totp_last_step = COALESCE(%s, totp_last_step),
                    password_hash = COALESCE(%s, password_hash)
                WHERE subject = %s
                """,
                (step, new_hash, user["subject"]),
            )
            conn.execute("DELETE FROM app_sessions WHERE expires_at <= %s", (moment,))
            token = secrets.token_urlsafe(32)
            expires_at = moment + timedelta(hours=SESSION_HOURS)
            conn.execute(
                "INSERT INTO app_sessions (token_sha256, subject, expires_at) VALUES (%s, %s, %s)",
                (_digest(token), user["subject"], expires_at),
            )
            audit(conn, username, "ok")
        return view(user, expires_at, token)

    @router.get("/api/v1/sesion", response_model=SessionView, response_model_exclude_none=True)
    def read_session(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> SessionView:
        with connect() as conn:
            user, session = current(conn, credentials)
        return view(user, session["expires_at"])

    @router.delete("/api/v1/sesion", status_code=204)
    def logout(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> Response:
        with connect() as conn:
            user, session = current(conn, credentials)
            conn.execute("DELETE FROM app_sessions WHERE token_sha256 = %s", (session["token_sha256"],))
            audit(conn, user["username"], "logout")
        return Response(status_code=204)

    @router.post("/api/v1/sesion/clave", status_code=204)
    def change_password(
        payload: PasswordChange, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> Response:
        with connect() as conn:
            user, session = current(conn, credentials)
            if not _verify_password(user["password_hash"], payload.actual):
                raise HTTPException(403, "La contraseña actual no coincide")
            conn.execute(
                "UPDATE app_users SET password_hash = %s, password_changed_at = %s WHERE subject = %s",
                (hasher.hash(payload.nueva), now(), user["subject"]),
            )
            # Cierra las otras sesiones abiertas con la contraseña anterior.
            conn.execute(
                "DELETE FROM app_sessions WHERE subject = %s AND token_sha256 <> %s",
                (user["subject"], session["token_sha256"]),
            )
            audit(conn, user["username"], "password_changed")
        return Response(status_code=204)

    @router.post("/api/v1/sesion/totp", response_model=TotpSetup)
    def start_totp(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> TotpSetup:
        with connect() as conn:
            user, _ = current(conn, credentials)
            if user["totp_secret"]:
                raise HTTPException(409, "El código de verificación ya está activo")
            secret = new_totp_secret()
            conn.execute("UPDATE app_users SET totp_pending = %s WHERE subject = %s", (secret, user["subject"]))
        return TotpSetup(secreto=secret, uri=totp_uri(secret, user["username"]))

    @router.post("/api/v1/sesion/totp/confirmar", status_code=204)
    def confirm_totp(
        payload: TotpCode, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> Response:
        with connect() as conn:
            user, _ = current(conn, credentials)
            pending = user["totp_pending"]
            step = verify_totp(pending, payload.codigo, now()) if pending else None
            if step is None:
                raise HTTPException(400, "Código incorrecto. Revisa la hora del teléfono e intenta de nuevo.")
            conn.execute(
                "UPDATE app_users SET totp_secret = totp_pending, totp_pending = NULL, totp_last_step = %s "
                "WHERE subject = %s",
                (step, user["subject"]),
            )
            audit(conn, user["username"], "totp_enabled")
        return Response(status_code=204)

    @router.post("/api/v1/sesion/totp/desactivar", status_code=204)
    def remove_totp(
        payload: TotpDisable, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> Response:
        with connect() as conn:
            user, _ = current(conn, credentials)
            if (
                not user["totp_secret"]
                or not _verify_password(user["password_hash"], payload.clave)
                or verify_totp(user["totp_secret"], payload.codigo, now(), user["totp_last_step"]) is None
            ):
                raise HTTPException(403, "Contraseña o código incorrectos")
            conn.execute(
                "UPDATE app_users SET totp_secret = NULL, totp_pending = NULL, totp_last_step = NULL "
                "WHERE subject = %s",
                (user["subject"],),
            )
            audit(conn, user["username"], "totp_disabled")
        return Response(status_code=204)

    return router
