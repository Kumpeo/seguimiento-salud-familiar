"""Consulta auditada de metadatos documentales del expediente."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from urllib.parse import unquote
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Header, HTTPException, Query, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .access_policy import Action, allows
from .document_mirror import DocumentMirror
from .document_ocr import extract_image_text
from .document_repository import DocumentMetadata, get_original, insert_document, list_documents
from .document_staging import DocumentTooLarge, EmptyDocument
from .document_storage import PrivateDocumentStorage, RejectedDocument
from .document_validation import ALLOWED_MIME, EXTENSIONS, DocumentValidationUnavailable, validate_document
from .records import ReadOutcome, RecordAccess, require_record_read
from .resource_audit import insert_resource_audit


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sha256: str
    mime: str
    size_bytes: int
    source: str
    document_date: date | None
    verification: str


class OcrReviewInput(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


def document_router(
    dsn: str,
    authenticate: Callable[[str], str | None],
    lookup: Callable[[str, str], RecordAccess | None],
    storage: PrivateDocumentStorage | None = None,
    validator: Callable = validate_document,
    enable_ocr: bool = False,
    mirror: DocumentMirror | None = None,
) -> APIRouter:
    router = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    def audit(subject: str | None, patient_id: str | None, outcome: ReadOutcome) -> None:
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            insert_resource_audit(
                conn,
                subject=subject,
                patient_id=patient_id,
                resource_type="document",
                resource_id=None,
                action="read",
                outcome=outcome,
            )

    @router.get("/api/v1/expedientes/{patient_id}/documentos", response_model=list[DocumentSummary])
    def read_documents(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> list[DocumentSummary]:
        patient = require_record_read(patient_id, credentials, authenticate, lookup, audit)
        return [DocumentSummary.model_validate(row) for row in list_documents(dsn, patient.id, limit=limit)]

    def authorize(
        patient_id: str,
        credentials: HTTPAuthorizationCredentials | None,
        permission: Action,
        action: str,
    ) -> tuple[str, str]:
        subject = authenticate(credentials.credentials) if credentials else None
        access = lookup(subject, patient_id) if subject is not None else None
        if subject is None or access is None or not allows(
            subject, access.family_id, access.patient, permission, access.grants, datetime.now(UTC)
        ):
            outcome = ReadOutcome.UNAUTHENTICATED if subject is None else ReadOutcome.DENIED
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_resource_audit(
                    conn, subject=subject, patient_id=None, resource_type="document",
                    resource_id=None, action=action, outcome=outcome,
                )
            if subject is None:
                raise HTTPException(401, "Se requiere autenticación", headers={"WWW-Authenticate": "Bearer"})
            raise HTTPException(404, "Expediente o documento no disponible")
        return subject, access.patient.id

    def persist_original(
        credentials: HTTPAuthorizationCredentials | None, patient_id: str, content: bytes,
        mime: str, source: str, day: date | None,
    ):
        if storage is None:
            raise HTTPException(503, "Almacenamiento documental no configurado")
        try:
            with storage.put_validated(BytesIO(content), lambda stream: validator(stream, mime)) as staged:
                key, size, digest = staged
                # La recepción y el análisis pueden tardar; no reutilizar un permiso revocado entre tanto.
                subject, patient_id = authorize(patient_id, credentials, Action.WRITE, "create")
                document = DocumentMetadata(uuid4(), digest, mime, size, source, day)
                with psycopg.connect(dsn, connect_timeout=5) as conn:
                    insert_document(conn, patient_id, key.hex, document)
                    insert_resource_audit(
                        conn, subject=subject, patient_id=patient_id, resource_type="document",
                        resource_id=document.id, action="create", outcome=ReadOutcome.ALLOWED,
                    )
                    patient_name = conn.execute(
                        "SELECT COALESCE(display_name, id) FROM records WHERE id = %s", (patient_id,)
                    ).fetchone()[0] if mirror else None
            if mirror is not None:
                mirror.try_save(patient_name, document.id, mime, source, day, content)
            return DocumentSummary.model_validate(document)
        except DocumentTooLarge as exc:
            raise HTTPException(413, "Archivo excede límite") from exc
        except (RejectedDocument, EmptyDocument) as exc:
            raise HTTPException(400, "Documento rechazado") from exc
        except DocumentValidationUnavailable as exc:
            raise HTTPException(503, "Validación documental no disponible") from exc

    @router.post("/api/v1/expedientes/{patient_id}/documentos", response_model=DocumentSummary, status_code=201)
    async def upload_document(
        patient_id: str,
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        x_document_source: str = Header(min_length=1, max_length=200),
        x_document_date: date | None = Header(default=None),
    ) -> DocumentSummary:
        _, authorized_id = await run_in_threadpool(authorize, patient_id, credentials, Action.WRITE, "create")
        if storage is None:
            raise HTTPException(503, "Almacenamiento documental no configurado")
        mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        # La web envía la descripción codificada (lleva tildes y los encabezados HTTP no las admiten).
        try:
            source = unquote(x_document_source, errors="strict").strip()
        except UnicodeDecodeError:
            source = ""
        if mime not in ALLOWED_MIME or not source or len(source) > 200 or any(ord(c) < 32 for c in source):
            raise HTTPException(400, "Tipo o procedencia no admitidos")
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > storage.max_bytes:
                raise HTTPException(413, "Archivo excede límite")
            content.extend(chunk)
        return await run_in_threadpool(
            persist_original, credentials, authorized_id, bytes(content), mime,
            source, x_document_date,
        )

    def read_verified_original(
        patient_id: str,
        document_id: UUID,
        credentials: HTTPAuthorizationCredentials | None,
    ) -> tuple[bytes, str]:
        subject, authorized_id = authorize(patient_id, credentials, Action.DOCUMENT, "read")
        if storage is None:
            raise HTTPException(503, "Almacenamiento documental no configurado")
        original = get_original(dsn, authorized_id, document_id)
        if original is None:
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                insert_resource_audit(
                    conn, subject=subject, patient_id=authorized_id, resource_type="document",
                    resource_id=None, action="read", outcome=ReadOutcome.DENIED,
                )
            raise HTTPException(404, "Expediente o documento no disponible")
        key, mime, size, digest = original
        if mime not in ALLOWED_MIME or not 0 < size <= storage.max_bytes:
            raise HTTPException(503, "Original no disponible")
        try:
            with storage.open_document(UUID(key)) as stream:
                content = stream.read(size + 1)
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Original no disponible") from exc
        if len(content) != size or sha256(content).hexdigest() != digest:
            raise HTTPException(503, "Original no disponible")
        with psycopg.connect(dsn, connect_timeout=5) as conn:
            insert_resource_audit(
                conn, subject=subject, patient_id=authorized_id, resource_type="document",
                resource_id=document_id, action="read", outcome=ReadOutcome.ALLOWED,
            )
        return content, mime

    @router.get("/api/v1/expedientes/{patient_id}/documentos/{document_id}/descarga")
    def download_document(
        patient_id: str,
        document_id: UUID,
        credentials: HTTPAuthorizationCredentials | None = Security(bearer),
    ):
        content, mime = read_verified_original(patient_id, document_id, credentials)
        size = len(content)
        extension = EXTENSIONS[mime]
        return StreamingResponse(
            (content[offset:offset + 65536] for offset in range(0, size, 65536)),
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="{document_id}.{extension}"',
                "Content-Length": str(size),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    if enable_ocr:
        @router.post("/api/v1/expedientes/{patient_id}/documentos/{document_id}/ocr/preview")
        def preview_ocr(
            patient_id: str,
            document_id: UUID,
            credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        ):
            content, mime = read_verified_original(patient_id, document_id, credentials)
            if mime not in {"image/png", "image/jpeg"}:
                raise HTTPException(415, "OCR disponible para imágenes PNG o JPEG")
            try:
                text = extract_image_text(content)
            except ValueError:
                raise HTTPException(422, "Imagen fuera de los límites de OCR") from None
            except RuntimeError:
                raise HTTPException(503, "Extracción de texto no disponible") from None
            return JSONResponse(
                {"source_id": str(document_id), "text": text, "status": "provisional"},
                headers={"Cache-Control": "no-store"},
            )

        @router.get("/api/v1/expedientes/{patient_id}/documentos/{document_id}/ocr/reviews/latest")
        def read_ocr_review(
            patient_id: str,
            document_id: UUID,
            credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        ):
            subject, authorized_id = authorize(patient_id, credentials, Action.DOCUMENT, "read")
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                review = conn.execute(
                    """
                    SELECT r.id, r.reviewed_at, r.reviewed_text
                    FROM document_ocr_reviews AS r
                    JOIN documents AS d ON d.id = r.document_id
                    WHERE d.patient_id = %s AND d.id = %s
                    ORDER BY r.reviewed_at DESC, r.id
                    LIMIT 1
                    """,
                    (authorized_id, document_id),
                ).fetchone()
                insert_resource_audit(
                    conn, subject=subject, patient_id=authorized_id, resource_type="document",
                    resource_id=document_id if review else None, action="read",
                    outcome=ReadOutcome.ALLOWED if review else ReadOutcome.DENIED,
                )
            if review is None:
                raise HTTPException(404, "Revisión no disponible")
            review_id, reviewed_at, reviewed_text = review
            return JSONResponse(
                {
                    "id": str(review_id), "source_id": str(document_id),
                    "reviewed_at": reviewed_at.isoformat(), "text": reviewed_text,
                },
                headers={"Cache-Control": "no-store"},
            )

        @router.post("/api/v1/expedientes/{patient_id}/documentos/{document_id}/ocr/reviews", status_code=201)
        def confirm_ocr_review(
            patient_id: str,
            document_id: UUID,
            review: OcrReviewInput,
            credentials: HTTPAuthorizationCredentials | None = Security(bearer),
        ):
            authorize(patient_id, credentials, Action.DOCUMENT, "create")
            subject, authorized_id = authorize(patient_id, credentials, Action.WRITE, "create")
            reviewed_text = review.text.strip()
            if not reviewed_text or "\x00" in reviewed_text:
                raise HTTPException(422, "El texto revisado debe ser válido")
            review_id = uuid4()
            with psycopg.connect(dsn, connect_timeout=5) as conn:
                inserted = conn.execute(
                    """
                    INSERT INTO document_ocr_reviews (id, document_id, reviewed_by, reviewed_text)
                    SELECT %s, id, %s, %s FROM documents
                    WHERE id = %s AND patient_id = %s AND mime IN ('image/png', 'image/jpeg')
                    RETURNING reviewed_at
                    """,
                    (review_id, subject, reviewed_text, document_id, authorized_id),
                ).fetchone()
                insert_resource_audit(
                    conn, subject=subject, patient_id=authorized_id, resource_type="document",
                    resource_id=document_id if inserted else None, action="create",
                    outcome=ReadOutcome.ALLOWED if inserted else ReadOutcome.DENIED,
                )
            if inserted is None:
                raise HTTPException(404, "Expediente o documento no disponible")
            return JSONResponse(
                {"id": str(review_id), "source_id": str(document_id), "reviewed_at": inserted[0].isoformat()},
                status_code=201, headers={"Cache-Control": "no-store"},
            )

    return router
