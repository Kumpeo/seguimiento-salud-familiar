from hashlib import sha256
from io import BytesIO

import pytest

from apps.api.document_staging import DocumentTooLarge, EmptyDocument, stage_document


def test_document_at_limit_is_rewound_and_closed(tmp_path):
    sample = b"archivo ficticio" * 5000
    with stage_document(BytesIO(sample), max_bytes=len(sample), directory=tmp_path) as staged:
        assert staged.size_bytes == len(sample)
        assert staged.sha256 == sha256(sample).hexdigest()
        assert staged.stream.read() == sample
    assert staged.stream.closed
    assert not list(tmp_path.iterdir())


def test_oversized_document_reads_at_most_one_extra_byte(tmp_path):
    source = BytesIO(b"x" * 100)
    with pytest.raises(DocumentTooLarge):
        with stage_document(source, max_bytes=10, directory=tmp_path):
            pytest.fail("oversized document was staged")
    assert source.tell() == 11
    assert not list(tmp_path.iterdir())


def test_empty_document_is_rejected(tmp_path):
    with pytest.raises(EmptyDocument):
        with stage_document(BytesIO(), max_bytes=10, directory=tmp_path):
            pytest.fail("empty document was staged")
    assert not list(tmp_path.iterdir())


def test_consumer_failure_closes_temporary_file(tmp_path):
    with pytest.raises(RuntimeError, match="ficticio"):
        with stage_document(BytesIO(b"x"), max_bytes=10, directory=tmp_path) as staged:
            raise RuntimeError("ficticio")
    assert staged.stream.closed
    assert not list(tmp_path.iterdir())
