"""Copia legible de cada documento en una carpeta que el servidor sincroniza con OneDrive.

La app escribe aquí y el servicio de respaldo la sube con `rclone copy` (nunca borra en OneDrive).
Estructura: <carpeta>/<Paciente>/<AAAA-MM-DD> <procedencia> [<id>].<ext>

El identificador corto al final evita choques de nombre y permite reconstruir la carpeta
completa sin duplicar archivos:

    python -m apps.api.document_mirror
"""

import logging
import re
import unicodedata
from datetime import date
from os import environ, replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from .document_validation import EXTENSIONS

log = logging.getLogger(__name__)
# Caracteres que OneDrive o Windows no aceptan en nombres.
FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def safe_name(text: str, fallback: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = FORBIDDEN.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:80] or fallback


class DocumentMirror:
    def __init__(self, directory: Path):
        self.directory = directory.resolve(strict=True)
        if not self.directory.is_dir():
            raise ValueError("La carpeta espejo no existe")

    def path_for(self, patient_name: str, document_id: UUID, mime: str, source: str, day: date | None) -> Path:
        folder = self.directory / safe_name(patient_name, "Sin nombre")
        stamp = day.isoformat() if day else "sin-fecha"
        name = f"{stamp} {safe_name(source, 'documento')} [{document_id.hex[:8]}].{EXTENSIONS[mime]}"
        return folder / name

    def save(self, patient_name: str, document_id: UUID, mime: str, source: str, day: date | None,
             content: bytes) -> Path:
        target = self.path_for(patient_name, document_id, mime, source, day)
        if target.exists():
            return target
        target.parent.mkdir(mode=0o750, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, prefix=".parcial-", delete=False) as temporary:
            temporary.write(content)
        replace(temporary.name, target)
        return target

    def try_save(self, *args) -> None:
        """La copia es secundaria: si falla, el documento ya quedó guardado y se puede reconstruir."""
        try:
            self.save(*args)
        except OSError:
            log.warning("No se pudo copiar el documento a la carpeta espejo", exc_info=True)


def rebuild(dsn: str, storage_dir: Path, mirror: DocumentMirror) -> int:
    import psycopg

    created = 0
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.storage_key, d.mime, d.source, d.document_date, COALESCE(r.display_name, r.id)
            FROM documents d JOIN records r ON r.id = d.patient_id ORDER BY d.uploaded_at
            """
        ).fetchall()
    for document_id, key, mime, source, day, patient in rows:
        if mime not in EXTENSIONS or mirror.path_for(patient, document_id, mime, source, day).exists():
            continue
        original = storage_dir / UUID(key).hex
        mirror.save(patient, document_id, mime, source, day, original.read_bytes())
        created += 1
    return created


if __name__ == "__main__":
    count = rebuild(
        environ["SALUD_RECORDS_DSN"],
        Path(environ["SALUD_DOCUMENT_STORAGE_DIR"]),
        DocumentMirror(Path(environ["SALUD_DOCUMENT_MIRROR_DIR"])),
    )
    print(f"Copias creadas: {count}")
