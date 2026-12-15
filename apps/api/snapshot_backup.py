"""Captura y recuperación de originales del piloto exclusivamente sintético."""

from collections.abc import Callable
from hashlib import sha256
from os import O_CREAT, O_EXCL, O_WRONLY, fdopen, open as open_fd
from pathlib import Path
from uuid import UUID

import psycopg

from .document_storage import PrivateDocumentStorage
from .synthetic_backup import MAX_PAYLOAD_BYTES, BackupContents, BackupError


def _manifest(conn: psycopg.Connection) -> dict[str, tuple[int, str]]:
    manifest = {}
    total = 0
    with conn.cursor() as cursor:
        cursor.execute("SELECT storage_key, size_bytes, sha256 FROM documents_all ORDER BY storage_key")
        for name, size, digest in cursor:
            try:
                key = UUID(name).hex
            except (ValueError, TypeError, AttributeError) as exc:
                raise BackupError("Identificador de original inválido") from exc
            if key in manifest or size <= 0:
                raise BackupError("Manifest de originales inválido")
            total += size
            if total > MAX_PAYLOAD_BYTES:
                raise BackupError("Respaldo supera el límite del piloto")
            manifest[key] = (size, digest)
    return manifest


def _verify(data: bytes, size: int, digest: str) -> None:
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise BackupError("Integridad del original inválida")


def capture_snapshot(
    dsn: str,
    directory: Path,
    dump_database: Callable[[str], bytes],
) -> BackupContents:
    """Usa una misma instantánea exportada para el volcado y los metadatos.

    Ejecutar con almacenamiento inmutable y sin procesos de eliminación activos.
    El llamador debe usar pg_dump --snapshot con el identificador recibido.
    """
    storage = PrivateDocumentStorage(directory, max_bytes=MAX_PAYLOAD_BYTES)
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
        manifest = _manifest(conn)
        dump = dump_database(snapshot)
        total = len(dump) + sum(size for size, _ in manifest.values())
        if not dump or total > MAX_PAYLOAD_BYTES:
            raise BackupError("Tamaño del respaldo inválido")
        documents = {}
        for name, (size, digest) in manifest.items():
            try:
                with storage.open_document(UUID(name)) as source:
                    data = source.read(size + 1)
            except OSError as exc:
                raise BackupError("Original no disponible para respaldo") from exc
            _verify(data, size, digest)
            documents[name] = data
        return BackupContents(dump, documents)


def restore_documents(conn: psycopg.Connection, contents: BackupContents, destination: Path) -> None:
    """Comprueba el conjunto completo contra PostgreSQL restaurado y crea un directorio nuevo."""
    manifest = _manifest(conn)
    if set(manifest) != set(contents.documents):
        raise BackupError("El conjunto de originales no coincide con la base restaurada")
    for name, (size, digest) in manifest.items():
        _verify(contents.documents[name], size, digest)
    destination.mkdir(mode=0o700, exist_ok=False)
    created = []
    try:
        for name, data in contents.documents.items():
            path = destination / name
            descriptor = open_fd(path, O_WRONLY | O_CREAT | O_EXCL, 0o600)
            created.append(path)
            with fdopen(descriptor, "wb") as target:
                target.write(data)
    except BaseException as exc:
        for path in created:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                exc.add_note("No se pudo eliminar un original durante la limpieza")
        try:
            destination.rmdir()
        except OSError:
            exc.add_note("No se pudo eliminar el directorio de restauración")
        raise
