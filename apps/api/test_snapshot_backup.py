from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import pytest

from apps.api import snapshot_backup
from apps.api.synthetic_backup import BackupContents


@pytest.mark.parametrize('unlink_fails', [False, True])
def test_restore_cleans_partial_files_after_write_failure(tmp_path, monkeypatch, unlink_fails):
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
        if unlink_fails:
            patch.setattr(Path, "unlink", fail_first_unlink)
        with pytest.raises(OSError, match="fallo de escritura simulado") as failure:
            snapshot_backup.restore_documents(None, BackupContents(b"ficticio", documents), destination)

    if unlink_fails:
        assert sorted(path.name for path in destination.iterdir()) == [first]
        assert any("limpieza" in note for note in failure.value.__notes__)
    else:
        assert not destination.exists()


def test_restore_removes_file_when_write_leaves_partial_bytes(tmp_path, monkeypatch):
    name = "1" * 32
    data = b"documento ficticio"
    monkeypatch.setattr(snapshot_backup, "_manifest", lambda _: {
        name: (len(data), sha256(data).hexdigest()),
    })
    open_file = snapshot_backup.fdopen

    class PartialWriter:
        def __init__(self, target):
            self.target = target

        def write(self, contents):
            self.target.write(contents[:3])
            self.target.flush()
            raise OSError("escritura parcial simulada")

    @contextmanager
    def fail_after_partial_write(descriptor, mode):
        with open_file(descriptor, mode) as target:
            yield PartialWriter(target)

    monkeypatch.setattr(snapshot_backup, "fdopen", fail_after_partial_write)
    destination = tmp_path / "restauracion"
    with pytest.raises(OSError, match="escritura parcial simulada"):
        snapshot_backup.restore_documents(None, BackupContents(b"ficticio", {name: data}), destination)

    assert not destination.exists()
