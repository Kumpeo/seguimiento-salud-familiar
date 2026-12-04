"""Valida archivos en cuarentena; cualquier fallo impide publicarlos."""

from os import getenv
from subprocess import SubprocessError, run
from typing import BinaryIO

ALLOWED_MIME = frozenset({"application/pdf", "image/png", "image/jpeg"})


class DocumentValidationUnavailable(RuntimeError):
    """Los servicios de validación no están disponibles."""


def validate_document(stream: BinaryIO, declared_mime: str) -> bool:
    """Comprueba tipo real mediante libmagic y analiza contenido con ClamAV."""
    if declared_mime not in ALLOWED_MIME:
        return False
    content = stream.read()
    try:
        detected = run(
            ["file", "--brief", "--mime-type", "-"],
            input=content, capture_output=True, timeout=10, check=True,
        ).stdout.decode("ascii").strip()
        if detected != declared_mime:
            return False
        database_dir = getenv("SALUD_CLAMAV_DATABASE_DIR")
        database_args = [f"--database={database_dir}"] if database_dir else []
        scan = run(
            [
                "clamscan", "--no-summary", "--official-db-only=yes",
                "--fail-if-cvd-older-than=7", "--alert-exceeds-max=yes", "--alert-encrypted=yes",
                "--max-scantime=45000", *database_args, "-",
            ],
            input=content, capture_output=True, timeout=60, check=False,
        )
        if scan.returncode == 1:
            return False
        if scan.returncode != 0:
            raise DocumentValidationUnavailable("Antivirus no disponible")
        return True
    except (OSError, UnicodeError, SubprocessError, RuntimeError) as exc:
        raise DocumentValidationUnavailable("Validación documental no disponible") from exc
