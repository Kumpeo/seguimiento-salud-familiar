"""Administración del hogar: integrantes, expedientes y permisos.

Todas las decisiones se toman con datos leídos del servidor en la misma
transacción que la escritura y su auditoría.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, time
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.rows import dict_row
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .access_policy import Action

RECORD_ID = r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$"
SCOPES = tuple(action.value for action in Action)
Scope = Literal["read", "write", "document", "report", "share", "audit"]


class WriteModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MemberCreate(WriteModel):
    oidc_subject: str = Field(min_length=1, max_length=200)
    display_name: str = Field(min_length=1, max_length=120)
    role: Literal["admin", "member"] = "member"


class RecordCreate(WriteModel):
    id: str = Field(pattern=RECORD_ID)
    display_name: str = Field(min_length=1, max_length=120)
    is_minor: bool
    owner_subject: str | None = Field(default=None, max_length=200)
    birth_date: date | None = None

    @model_validator(mode="after")
    def owner_matches_age(self):
        if self.is_minor and (self.owner_subject is not None or self.birth_date is None):
            raise ValueError("Un expediente de menor no tiene titular y requiere fecha de nacimiento")
        if not self.is_minor and not self.owner_subject:
            raise ValueError("Un expediente de adulto requiere su cuenta titular")
        return self


class GrantCreate(WriteModel):
    record_id: str = Field(max_length=64)
    account_subject: str = Field(min_length=1, max_length=200)
    scopes: list[Scope] = Field(min_length=1, max_length=6)
    expires_at: AwareDatetime | None = None


class GrantRevoke(WriteModel):
    record_id: str = Field(max_length=64)
    account_subject: str = Field(min_length=1, max_length=200)
    scopes: list[Scope] | None = None


class MemberView(BaseModel):
    oidc_subject: str
    display_name: str | None
    role: str


class RecordView(BaseModel):
    id: str
    display_name: str | None
    is_minor: bool
    owner_subject: str | None
    birth_date: date | None
    permissions: list[str]
    manageable: bool


class GrantView(BaseModel):
    record_id: str
    account_subject: str
    scope: str
    starts_at: datetime
    expires_at: datetime
    revoked: bool


class HouseholdView(BaseModel):
    family_id: str
    me: str
    role: str
    members: list[MemberView]
    records: list[RecordView]
    grants: list[GrantView]


def adulthood(birth_date: date) -> datetime:
    """Momento en que vence la representación: el día en que cumple 18 años."""
    try:
        birthday = birth_date.replace(year=birth_date.year + 18)
    except ValueError:  # 29 de febrero
        birthday = date(birth_date.year + 18, 3, 1)
    return datetime.combine(birthday, time.min, tzinfo=UTC)


def _audit(conn, actor, family_id, action, outcome, *, record_id=None, target=None) -> None:
    conn.execute(
        """
        INSERT INTO household_audit (actor_subject, family_id, record_id, action, target, outcome)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (actor, family_id, record_id, action, target, outcome),
    )


def _membership(conn, subject: str) -> dict | None:
    rows = conn.execute(
        "SELECT family_id, role FROM record_memberships WHERE account_id = %s",
        (subject,),
    ).fetchall()
    if len(rows) != 1:
        return None
    return rows[0]


def _active_scopes(conn, record_id: str, subject: str, now: datetime) -> set[str]:
    rows = conn.execute(
        """
        SELECT DISTINCT scope FROM record_grants
        WHERE record_id = %s AND account_id = %s AND NOT revoked
          AND starts_at <= %s AND %s < expires_at
        """,
        (record_id, subject, now, now),
    ).fetchall()
    return {row["scope"] for row in rows}


def _permissions(record: dict, subject: str, scopes: set[str]) -> list[str]:
    if not record["is_minor"] and record["owner_id"] == subject:
        return list(SCOPES)
    return sorted(scopes)


def _can_manage(record: dict, subject: str, role: str, scopes: set[str]) -> bool:
    """El titular delega su expediente; en menores administra el hogar o quien tenga facultad."""
    if not record["is_minor"]:
        return record["owner_id"] == subject
    return role == "admin" or "share" in scopes


def household_router(dsn: str, authenticate: Callable[[str], str | None]) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def subject_of(credentials: HTTPAuthorizationCredentials | None) -> str:
        subject = authenticate(credentials.credentials) if credentials else None
        if subject is None:
            raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
        return subject

    def connect():
        return psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row)

    @router.get("/api/v1/hogar", response_model=HouseholdView)
    def read_household(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> HouseholdView:
        subject = subject_of(credentials)
        now = datetime.now(UTC)
        with connect() as conn:
            membership = _membership(conn, subject)
            if membership is None:
                _audit(conn, subject, None, "read_household", "denied")
                conn.commit()
                raise HTTPException(404, "Hogar no encontrado")
            family_id, role = membership["family_id"], membership["role"]
            members = conn.execute(
                """
                SELECT account_id AS oidc_subject, display_name, role FROM record_memberships
                WHERE family_id = %s ORDER BY role, display_name NULLS LAST, account_id
                """,
                (family_id,),
            ).fetchall()
            records = conn.execute(
                """
                SELECT id, display_name, is_minor, owner_id, birth_date FROM records
                WHERE family_id = %s ORDER BY is_minor, display_name NULLS LAST, id
                """,
                (family_id,),
            ).fetchall()
            visible: list[RecordView] = []
            managed: list[str] = []
            for record in records:
                scopes = _active_scopes(conn, record["id"], subject, now)
                permissions = _permissions(record, subject, scopes)
                manageable = _can_manage(record, subject, role, scopes)
                if not permissions and not manageable:
                    continue
                if manageable:
                    managed.append(record["id"])
                visible.append(RecordView(
                    id=record["id"], display_name=record["display_name"], is_minor=record["is_minor"],
                    owner_subject=record["owner_id"], birth_date=record["birth_date"],
                    permissions=permissions, manageable=manageable,
                ))
            grants = conn.execute(
                """
                SELECT record_id, account_id AS account_subject, scope, starts_at, expires_at, revoked
                FROM record_grants WHERE record_id = ANY(%s)
                ORDER BY record_id, account_id, scope, starts_at DESC
                """,
                (managed,),
            ).fetchall() if managed else []
            _audit(conn, subject, family_id, "read_household", "allowed")
        return HouseholdView(
            family_id=family_id, me=subject, role=role,
            members=[MemberView(**row) for row in members],
            records=visible, grants=[GrantView(**row) for row in grants],
        )

    @router.post("/api/v1/hogar/miembros", response_model=MemberView, status_code=201)
    def add_member(
        payload: MemberCreate, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> MemberView:
        subject = subject_of(credentials)
        with connect() as conn:
            membership = _membership(conn, subject)
            if membership is None or membership["role"] != "admin":
                family_id = membership["family_id"] if membership else None
                _audit(conn, subject, family_id, "add_member", "denied", target=payload.oidc_subject)
                conn.commit()
                raise HTTPException(403, "Acción no permitida")
            family_id = membership["family_id"]
            existing = conn.execute(
                "SELECT 1 FROM record_memberships WHERE account_id = %s", (payload.oidc_subject,)
            ).fetchone()
            if existing:
                _audit(conn, subject, family_id, "add_member", "denied", target=payload.oidc_subject)
                conn.commit()
                raise HTTPException(409, "La cuenta ya pertenece a un hogar")
            conn.execute(
                "INSERT INTO record_accounts VALUES (%s) ON CONFLICT DO NOTHING", (payload.oidc_subject,)
            )
            conn.execute(
                """
                INSERT INTO record_memberships (family_id, account_id, role, display_name)
                VALUES (%s, %s, %s, %s)
                """,
                (family_id, payload.oidc_subject, payload.role, payload.display_name),
            )
            _audit(conn, subject, family_id, "add_member", "allowed", target=payload.oidc_subject)
        return MemberView(**payload.model_dump())

    @router.post("/api/v1/hogar/expedientes", response_model=RecordView, status_code=201)
    def create_record(
        payload: RecordCreate, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> RecordView:
        subject = subject_of(credentials)
        now = datetime.now(UTC)
        with connect() as conn:
            membership = _membership(conn, subject)
            family_id = membership["family_id"] if membership else None
            owner_ok = payload.owner_subject is None or conn.execute(
                "SELECT 1 FROM record_memberships WHERE family_id = %s AND account_id = %s",
                (family_id, payload.owner_subject),
            ).fetchone() is not None
            taken = conn.execute("SELECT 1 FROM records WHERE id = %s", (payload.id,)).fetchone()
            owned = payload.owner_subject is not None and conn.execute(
                "SELECT 1 FROM records WHERE owner_id = %s", (payload.owner_subject,)
            ).fetchone() is not None
            if membership is None or membership["role"] != "admin" or not owner_ok or taken or owned:
                _audit(conn, subject, family_id, "create_record", "denied", target=payload.id)
                conn.commit()
                status = 403 if membership is None or membership["role"] != "admin" else 409
                raise HTTPException(status, "No se puede crear el expediente")
            if payload.is_minor and adulthood(payload.birth_date) <= now:
                _audit(conn, subject, family_id, "create_record", "denied", target=payload.id)
                conn.commit()
                raise HTTPException(422, "La fecha de nacimiento corresponde a un adulto")
            conn.execute(
                """
                INSERT INTO records (id, family_id, is_minor, owner_id, display_name, birth_date)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (payload.id, family_id, payload.is_minor, payload.owner_subject,
                 payload.display_name, payload.birth_date),
            )
            permissions: list[str] = list(SCOPES) if payload.owner_subject == subject else []
            if payload.is_minor:
                # Quienes administran el hogar (en el MVP, ambos adultos) quedan como
                # representantes hasta la mayoría de edad.
                admins = [row["account_id"] for row in conn.execute(
                    "SELECT account_id FROM record_memberships WHERE family_id = %s AND role = 'admin'",
                    (family_id,),
                ).fetchall()]
                for admin in admins:
                    for scope in SCOPES:
                        conn.execute(
                            """
                            INSERT INTO record_grants
                                (record_id, account_id, scope, starts_at, expires_at, granted_by)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (payload.id, admin, scope, now, adulthood(payload.birth_date), subject),
                        )
                permissions = list(SCOPES)
            _audit(conn, subject, family_id, "create_record", "allowed", record_id=payload.id, target=payload.id)
        return RecordView(
            id=payload.id, display_name=payload.display_name, is_minor=payload.is_minor,
            owner_subject=payload.owner_subject, birth_date=payload.birth_date,
            permissions=sorted(permissions), manageable=True,
        )

    def _load_record(conn, record_id: str, family_id: str) -> dict | None:
        return conn.execute(
            "SELECT id, family_id, is_minor, owner_id, birth_date FROM records WHERE id = %s AND family_id = %s",
            (record_id, family_id),
        ).fetchone()

    @router.post("/api/v1/hogar/permisos", response_model=list[GrantView], status_code=201)
    def grant(
        payload: GrantCreate, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> list[GrantView]:
        subject = subject_of(credentials)
        now = datetime.now(UTC)
        target = f"{payload.account_subject}:{','.join(sorted(set(payload.scopes)))}"
        with connect() as conn:
            membership = _membership(conn, subject)
            family_id = membership["family_id"] if membership else None
            record = _load_record(conn, payload.record_id, family_id) if family_id else None
            grantee = family_id and conn.execute(
                "SELECT 1 FROM record_memberships WHERE family_id = %s AND account_id = %s",
                (family_id, payload.account_subject),
            ).fetchone()
            allowed = (
                record is not None and grantee
                and payload.account_subject != subject
                and payload.account_subject != record["owner_id"]
                and _can_manage(record, subject, membership["role"], _active_scopes(conn, record["id"], subject, now))
            )
            limit = adulthood(record["birth_date"]) if record and record["is_minor"] and record["birth_date"] else None
            expires_at = payload.expires_at or limit or datetime(9999, 12, 31, tzinfo=UTC)
            if limit is not None:
                expires_at = min(expires_at, limit)
            if not allowed or expires_at <= now:
                _audit(conn, subject, family_id, "grant", "denied", record_id=payload.record_id, target=target)
                conn.commit()
                raise HTTPException(404 if record is None else 403, "No se puede otorgar el permiso")
            created = []
            for scope in sorted(set(payload.scopes)):
                created.append(conn.execute(
                    """
                    INSERT INTO record_grants (record_id, account_id, scope, starts_at, expires_at, granted_by)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING record_id, account_id AS account_subject, scope, starts_at, expires_at, revoked
                    """,
                    (record["id"], payload.account_subject, scope, now, expires_at, subject),
                ).fetchone())
            _audit(conn, subject, family_id, "grant", "allowed", record_id=record["id"], target=target)
        return [GrantView(**row) for row in created]

    @router.post("/api/v1/hogar/permisos/revocar", response_model=list[GrantView])
    def revoke(
        payload: GrantRevoke, credentials: HTTPAuthorizationCredentials | None = Security(bearer)
    ) -> list[GrantView]:
        subject = subject_of(credentials)
        now = datetime.now(UTC)
        scopes = sorted(set(payload.scopes or SCOPES))
        target = f"{payload.account_subject}:{','.join(scopes)}"
        with connect() as conn:
            membership = _membership(conn, subject)
            family_id = membership["family_id"] if membership else None
            record = _load_record(conn, payload.record_id, family_id) if family_id else None
            if record is None or not _can_manage(
                record, subject, membership["role"], _active_scopes(conn, record["id"], subject, now)
            ):
                _audit(conn, subject, family_id, "revoke", "denied", record_id=payload.record_id, target=target)
                conn.commit()
                raise HTTPException(404 if record is None else 403, "No se puede revocar el permiso")
            revoked = conn.execute(
                """
                UPDATE record_grants SET revoked = true, revoked_at = %s
                WHERE record_id = %s AND account_id = %s AND scope = ANY(%s) AND NOT revoked
                RETURNING record_id, account_id AS account_subject, scope, starts_at, expires_at, revoked
                """,
                (now, record["id"], payload.account_subject, scopes),
            ).fetchall()
            _audit(conn, subject, family_id, "revoke", "allowed", record_id=record["id"], target=target)
        return [GrantView(**row) for row in revoked]

    return router
