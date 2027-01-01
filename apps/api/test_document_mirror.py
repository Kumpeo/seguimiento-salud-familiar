from datetime import date
from uuid import UUID

from apps.api.document_mirror import DocumentMirror, safe_name

DOC = UUID("12345678-0000-0000-0000-000000000000")


def test_readable_copy_uses_patient_date_and_source(tmp_path):
    mirror = DocumentMirror(tmp_path)
    path = mirror.save("Sofía Tapia", DOC, "application/pdf", "Cardiología: informe", date(2026, 3, 14), b"%PDF")
    assert path == tmp_path / "Sofía Tapia" / "2026-03-14 Cardiología informe [12345678].pdf"
    assert path.read_bytes() == b"%PDF"
    # Es idempotente: no reescribe ni duplica.
    assert mirror.save("Sofía Tapia", DOC, "application/pdf", "Cardiología: informe", date(2026, 3, 14), b"x") == path
    assert path.read_bytes() == b"%PDF"
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_names_are_safe_for_onedrive():
    assert safe_name('  a/b\\c:d*e?"f<g>h|  ', "x") == "a b c d e f g h"
    assert safe_name("../..", "x") == "x"
    assert safe_name("", "documento") == "documento"


def test_mirror_failure_does_not_break_upload(tmp_path):
    mirror = DocumentMirror(tmp_path)
    (tmp_path / "Ana").write_text("no es carpeta")
    mirror.try_save("Ana", DOC, "image/png", "foto", None, b"x")
