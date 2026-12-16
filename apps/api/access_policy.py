"""Política de expedientes para cuentas adultas del piloto."""
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Action(StrEnum):
    READ = "read"
    WRITE = "write"
    DOCUMENT = "document"
    REPORT = "report"
    SHARE = "share"
    AUDIT = "audit"


@dataclass(frozen=True)
class Patient:
    id: str
    family_id: str
    is_minor: bool
    owner_id: str | None = None


@dataclass(frozen=True)
class Grant:
    account_id: str
    patient_id: str
    scopes: frozenset[Action]
    starts_at: datetime
    expires_at: datetime
    revoked: bool = False


def allows(
    account_id: str,
    family_id: str,
    patient: Patient,
    action: Action,
    grants: tuple[Grant, ...],
    now: datetime,
) -> bool:
    """Evalúa solo identidades y permisos ya obtenidos del servidor."""
    if patient.family_id != family_id:
        return False
    # El titular adulto lo puede todo en su expediente y decide qué delega (MVP: el otro
    # adulto del hogar suele recibir todos los alcances para ingresar datos).
    if not patient.is_minor and patient.owner_id == account_id:
        return True
    return any(
        grant.account_id == account_id
        and grant.patient_id == patient.id
        and action in grant.scopes
        and not grant.revoked
        and grant.starts_at <= now < grant.expires_at
        for grant in grants
    )
