import base64
import hashlib
import json

import pytest
from cryptography.fernet import Fernet

from apps.api import synthetic_backup
from apps.api.synthetic_backup import BackupContents, BackupError, decrypt_backup, encrypt_backup


def test_round_trip():
    contents = BackupContents(b"base ficticia", {"documento-ficticio": b"archivo ficticio"})
    key = Fernet.generate_key()
    token = encrypt_backup(contents, key)
    assert b"base ficticia" not in token
    assert b"archivo ficticio" not in token
    assert decrypt_backup(token, key) == contents


def test_wrong_key_and_corruption_rejected():
    key = Fernet.generate_key()
    token = encrypt_backup(BackupContents(b"base ficticia", {}), key)
    with pytest.raises(BackupError):
        decrypt_backup(token, Fernet.generate_key())
    corrupted = bytearray(base64.urlsafe_b64decode(token))
    corrupted[-1] ^= 1
    with pytest.raises(BackupError):
        decrypt_backup(base64.urlsafe_b64encode(corrupted), key)


def test_invalid_inner_manifest_rejected():
    key = Fernet.generate_key()
    payload = {
        "version": 1,
        "database": {
            "data": base64.b64encode(b"base ficticia").decode("ascii"),
            "sha256": hashlib.sha256(b"otro").hexdigest(),
        },
        "documents": {},
    }
    with pytest.raises(BackupError):
        decrypt_backup(Fernet(key).encrypt(json.dumps(payload).encode()), key)


def test_empty_database_rejected():
    with pytest.raises(BackupError):
        encrypt_backup(BackupContents(b"", {}), Fernet.generate_key())


def test_encrypt_backup_rejects_oversized_encrypted_package(monkeypatch):
    monkeypatch.setattr(synthetic_backup, "MAX_ENCRYPTED_BYTES", 1536)
    contents = BackupContents(b"base ficticia", {f"{i:032x}": b"x" for i in range(20)})

    with pytest.raises(BackupError, match="supera el límite"):
        encrypt_backup(contents, Fernet.generate_key())


def test_encrypted_package_limit_is_inclusive(monkeypatch):
    contents = BackupContents(b"base ficticia", {"documento-ficticio": b"archivo"})
    key = Fernet.generate_key()
    token = encrypt_backup(contents, key)

    monkeypatch.setattr(synthetic_backup, "MAX_ENCRYPTED_BYTES", len(token))
    assert len(encrypt_backup(contents, key)) == len(token)
    assert decrypt_backup(token, key) == contents

    monkeypatch.setattr(synthetic_backup, "MAX_ENCRYPTED_BYTES", len(token) - 1)
    with pytest.raises(BackupError, match="supera el límite"):
        encrypt_backup(contents, key)
    with pytest.raises(BackupError, match="supera el límite"):
        decrypt_backup(token, key)
