"""Cifrado y verificación de respaldos del piloto sintético.

Las claves se proporcionan externamente. El formato v1 usa Fernet (cifrado
autenticado) y conserva el hash SHA-256 de cada elemento del respaldo.
No realiza conexiones a bases ni restaura archivos sobre datos existentes.
"""

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken

MAX_PAYLOAD_BYTES = 16 * 1024 * 1024
MAX_ENCRYPTED_BYTES = 3 * MAX_PAYLOAD_BYTES


class BackupError(ValueError):
    """El respaldo se rechazó sin exponer contenido."""


@dataclass(frozen=True)
class BackupContents:
    database_dump: bytes
    documents: dict[str, bytes]


def _encode(data: bytes) -> dict[str, str]:
    return {
        "data": base64.b64encode(data).decode("ascii"),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _decode(entry: dict[str, str]) -> bytes:
    data = base64.b64decode(entry["data"], validate=True)
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise BackupError("Integridad del respaldo inválida")
    return data


def encrypt_backup(contents: BackupContents, key: bytes) -> bytes:
    """Cifra en memoria una instantánea pequeña del piloto, con clave externa."""
    if not contents.database_dump:
        raise BackupError("Respaldo de base vacío")
    total = len(contents.database_dump) + sum(map(len, contents.documents.values()))
    if total > MAX_PAYLOAD_BYTES:
        raise BackupError("Respaldo supera el límite del piloto")
    payload = json.dumps({
        "version": 1,
        "database": _encode(contents.database_dump),
        "documents": {name: _encode(data) for name, data in contents.documents.items()},
    }, sort_keys=True).encode("utf-8")
    token = Fernet(key).encrypt(payload)
    if len(token) > MAX_ENCRYPTED_BYTES:
        raise BackupError("Respaldo supera el límite del piloto")
    return token


def decrypt_backup(token: bytes, key: bytes) -> BackupContents:
    """Autentica y verifica todos los elementos antes de entregar el contenido."""
    if len(token) > MAX_ENCRYPTED_BYTES:
        raise BackupError("Respaldo supera el límite del piloto")
    try:
        payload = json.loads(Fernet(key).decrypt(token))
        if payload["version"] != 1 or not isinstance(payload["documents"], dict):
            raise BackupError("Formato del respaldo inválido")
        contents = BackupContents(
            database_dump=_decode(payload["database"]),
            documents={name: _decode(entry) for name, entry in payload["documents"].items()},
        )
        total = len(contents.database_dump) + sum(map(len, contents.documents.values()))
        if not contents.database_dump or total > MAX_PAYLOAD_BYTES:
            raise BackupError("Tamaño del respaldo inválido")
    except (InvalidToken, KeyError, TypeError, AttributeError, UnicodeError, binascii.Error, ValueError) as exc:
        raise BackupError("No fue posible verificar el respaldo") from exc
    return contents
