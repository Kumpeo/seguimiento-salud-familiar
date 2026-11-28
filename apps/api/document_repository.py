"""Persistencia de metadatos de documentos para un expediente autorizado."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

import psycopg
from psycopg.rows import class_row


@dataclass(frozen=True)
class DocumentMetadata:
    id: UUID
    sha256: str
    mime: str
    size_bytes: int
    source: str
    document_date: date | None
    verification: str = "documental"


def insert_document(
    conn: psycopg.Connection,
    patient_id: str,
    storage_key: str,
    document: DocumentMetadata,
) -> None:
    """Registra metadatos de un archivo ya aprobado en la transacción del llamador."""
    conn.execute(
        """
        INSERT INTO documents
            (id, patient_id, storage_key, sha256, mime, size_bytes, source, document_date, verification)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            document.id, patient_id, storage_key, document.sha256, document.mime,
            document.size_bytes, document.source, document.document_date, document.verification,
        ),
    )


def list_documents(dsn: str, patient_id: str, *, limit: int = 50) -> list[DocumentMetadata]:
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")

    with psycopg.connect(dsn, connect_timeout=5, row_factory=class_row(DocumentMetadata)) as conn:
        return conn.execute(
            """
            SELECT id, sha256, mime, size_bytes, source, document_date, verification
            FROM documents
            WHERE patient_id = %s
            ORDER BY document_date DESC NULLS LAST, id DESC
            LIMIT %s
            """,
            (patient_id, limit),
        ).fetchall()


def get_original(
    dsn: str, patient_id: str, document_id: UUID
) -> tuple[str, str, int, str] | None:
    """Obtiene datos para servir un original de un expediente ya autorizado."""
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        return conn.execute(
            """
            SELECT storage_key, mime, size_bytes, sha256
            FROM documents
            WHERE patient_id = %s AND id = %s
            """,
            (patient_id, document_id),
        ).fetchone()
