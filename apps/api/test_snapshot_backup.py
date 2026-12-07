from hashlib import sha256
from pathlib import Path

import pytest

from apps.api import snapshot_backup
from apps.api.synthetic_backup import BackupContents


def test_restore_continues_cleanup_after_unlink_fails(tmp_path, monkeypatch):
    documents = {f"{i:032x}": bytes([i]) for i in range(3)}
    first, second, third = documents
    manifest = {key: (len(data), sha256(data).hexdigest()) for key, data in documents.items()}
    monkeypatch.setattr(snapshot_backup, "_manifest", lambda conn: manifest)
    open_fd = snapshot_backup.open_fd
    unlink = Path.unlink

    def fail_third_open(path, *args):
        if path.name == third:
            raise OSError("fallo de escritura simulado")
        return open_fd(path, *args)

    def fail_first_unlink(path, *args, **kwargs):
        if path.name == first:
            raise PermissionError("fallo de limpieza simulado")
        return unlink(path, *args, **kwargs)

    destination = tmp_path / "restauracion"
    with monkeypatch.context() as patch:
        patch.setattr(snapshot_backup, "open_fd", fail_third_open)
        patch.setattr(Path, "unlink", fail_first_unlink)
        with pytest.raises(OSError, match="fallo de escritura simulado") as failure:
            snapshot_backup.restore_documents(None, BackupContents(b"ficticio", documents), destination)

    assert (destination / first).is_file()
    assert not (destination / second).exists()
    assert not (destination / third).exists()
    assert any("limpieza" in note for note in failure.value.__notes__)
