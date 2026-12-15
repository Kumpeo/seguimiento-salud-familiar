from unittest.mock import Mock

import pytest

from apps.api.identity import TokenVerifier


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        (None, None),
        ({"sub": "fake", "email": "a@example.invalid"}, None),
        ({"sub": "fake", "email_verified": False, "email": "a@example.invalid"}, None),
        ({"sub": "fake", "email_verified": "true", "email": "a@example.invalid"}, None),
        ({"sub": "fake", "email_verified": True, "email": ""}, None),
        ({"sub": "fake", "email_verified": True, "email": "a@example.invalid"}, ("fake", "a@example.invalid")),
    ],
)
def test_verified_recipient(monkeypatch, claims, expected):
    verifier = TokenVerifier("https://identity.example.invalid", "2")
    validate = Mock(return_value=claims)
    monkeypatch.setattr(verifier, "_verified_claims", validate)
    assert verifier.verified_recipient("token-ficticio") == expected
    validate.assert_called_once_with("token-ficticio")
