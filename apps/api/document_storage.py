"""Almacén privado del piloto; recibe documentos previamente validados."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from os import O_CREAT, O_EXCL, O_WRONLY, fdopen, open as open_fd
from pathlib import Path
from shutil import copyfileobj
from typing import BinaryIO
from uuid import UUID, uuid4

from .document_staging import stage_document


class RejectedDocument(ValueError):
    """El validador no aprobó el documento."""


class PrivateDocumentStorage:
    """Guarda objetos bajo identificadores generados por el servidor."""

    def __init__(self, directory: Path, *, max_bytes: int):
        self.directory = directory.resolve(strict=True)
        if not self.directory.is_dir():
            raise ValueError("expected private storage directory")
        if max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes

    @contextmanager
    def put_validated(
        self,
        source: BinaryIO,
        validate: Callable[[BinaryIO], bool],
    ) -> Iterator[tuple[UUID, int, str]]:
        """Exige aprobación del validador y revierte el archivo ante un fallo del llamador."""
        with stage_document(source, max_bytes=self.max_bytes, directory=self.directory) as staged:
            if not validate(staged.stream):
                raise RejectedDocument("document not approved")
            staged.stream.seek(0)
            key = uuid4()
            path = self.directory / key.hex
            # La apertura exclusiva evita sobrescribir otro objeto.
            descriptor = open_fd(path, O_WRONLY | O_CREAT | O_EXCL, 0o600)
            try:
                with fdopen(descriptor, "wb") as target:
                    copyfileobj(staged.stream, target, length=65536)
                yield key, staged.size_bytes, staged.sha256
            except BaseException:
                path.unlink(missing_ok=True)
                raise

    @contextmanager
    def open_document(self, key: UUID) -> Iterator[BinaryIO]:
        """Abre exclusivamente una clave del almacén obtenida por un llamador autorizado."""
        with (self.directory / key.hex).open("rb") as source:
            yield source
