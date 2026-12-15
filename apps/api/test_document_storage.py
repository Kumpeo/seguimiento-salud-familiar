from hashlib import sha256
from io import BytesIO

import pytest

from apps.api.document_storage import PrivateDocumentStorage, RejectedDocument


def test_validated_document_roundtrip(tmp_path):
    storage = PrivateDocumentStorage(tmp_path, max_bytes=100)
    sample = b"documento ficticio"
    with storage.put_validated(BytesIO(sample), lambda stream: stream.read() == sample) as result:
        key, length, digest = result
        assert length == len(sample)
        assert digest == sha256(sample).hexdigest()
    with storage.open_document(key) as source:
        assert source.read() == sample
    assert len(list(tmp_path.iterdir())) == 1


def test_rejected_document_is_not_published(tmp_path):
    storage = PrivateDocumentStorage(tmp_path, max_bytes=100)
    with pytest.raises(RejectedDocument):
        with storage.put_validated(BytesIO(b"documento ficticio"), lambda _: False):
            pytest.fail("documento no aprobado")
    assert not list(tmp_path.iterdir())


def test_metadata_failure_removes_document(tmp_path):
    storage = PrivateDocumentStorage(tmp_path, max_bytes=100)
    with pytest.raises(RuntimeError, match="ficticio"):
        with storage.put_validated(BytesIO(b"documento ficticio"), lambda _: True):
            raise RuntimeError("fallo ficticio de persistencia")
    assert not list(tmp_path.iterdir())
