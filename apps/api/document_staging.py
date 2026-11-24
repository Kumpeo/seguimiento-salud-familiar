"""Recepción temporal de un documento antes de validarlo y almacenarlo."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from typing import BinaryIO


class EmptyDocument(ValueError):
    pass


class DocumentTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class StagedDocument:
    stream: BinaryIO
    size_bytes: int
    sha256: str


@contextmanager
def stage_document(
    source: BinaryIO, *, max_bytes: int, directory: Path
) -> Iterator[StagedDocument]:
    """Copia a un archivo temporal privado y lo cierra al salir del contexto."""
    if max_bytes < 1:
        raise ValueError("max_bytes must be positive")

    digest = sha256()
    size = 0
    with TemporaryFile(mode="w+b", dir=directory) as staged:
        while chunk := source.read(min(65536, max_bytes - size + 1)):
            size += len(chunk)
            if size > max_bytes:
                raise DocumentTooLarge("document exceeds the configured limit")
            digest.update(chunk)
            staged.write(chunk)

        if size == 0:
            raise EmptyDocument("document is empty")

        staged.seek(0)
        yield StagedDocument(staged, size, digest.hexdigest())
