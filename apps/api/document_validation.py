"""Valida documentos por su contenido real, sin antivirus (MVP liviano).

Solo se aceptan PDF, JPEG, PNG y HEIC (fotos del iPhone). El tipo declarado debe coincidir
con la firma del archivo, y se rechazan los PDF con elementos activos (JavaScript, acciones
automáticas, ejecución de programas o archivos incrustados), que un informe médico no necesita.
"""

import re
from typing import BinaryIO

EXTENSIONS = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/heic": "heic",
}
ALLOWED_MIME = frozenset(EXTENSIONS)
HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1"}
# Nombres PDF con elementos activos; también se detectan escritos con #xx (p. ej. /J#61vaScript).
ACTIVE_PDF = re.compile(rb"/(JavaScript|JS|Launch|OpenAction|AA|EmbeddedFile|RichMedia|XFA)\b")
PDF_NAME_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")


class DocumentValidationUnavailable(RuntimeError):
    """Se conserva por compatibilidad: la validación local ya no depende de servicios externos."""


def detect_mime(head: bytes) -> str | None:
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in HEIC_BRANDS:
        return "image/heic"
    return None


def _pdf_is_passive(content: bytes) -> bool:
    if b"%%EOF" not in content[-2048:]:
        return False
    normalized = PDF_NAME_ESCAPE.sub(lambda match: bytes([int(match.group(1), 16)]), content)
    return ACTIVE_PDF.search(normalized) is None


def validate_document(stream: BinaryIO, declared_mime: str) -> bool:
    if declared_mime not in ALLOWED_MIME:
        return False
    content = stream.read()
    if detect_mime(content[:32]) != declared_mime:
        return False
    if declared_mime == "application/pdf":
        return _pdf_is_passive(content)
    if declared_mime == "image/jpeg":
        return content.rstrip(b"\x00").endswith(b"\xff\xd9")
    if declared_mime == "image/png":
        return content.endswith(b"IEND\xaeB`\x82")
    return True
