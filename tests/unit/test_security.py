"""Auth primitives (M1.2 RED): password hashing + signed bearer tokens."""

from datetime import UTC, datetime, timedelta

import pytest
from retailops.infrastructure.security import (
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)


def test_password_hash_roundtrip_and_wrong_password_rejected() -> None:
    stored = hash_password("correct horse battery staple")
    assert stored.startswith("pbkdf2_sha256$")
    assert verify_password("correct horse battery staple", stored)
    assert not verify_password("wrong", stored)


def test_token_roundtrip_carries_subject_and_expiry() -> None:
    now = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    token = create_access_token(
        subject="analyst-ist", secret="test-secret", now=now, ttl_minutes=60
    )
    claims = verify_access_token(
        token, secret="test-secret", now=now + timedelta(minutes=30)
    )
    assert claims.subject == "analyst-ist"
    assert claims.expires_at > now


def test_expired_token_rejected() -> None:
    now = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    token = create_access_token(
        subject="analyst-ist", secret="test-secret", now=now, ttl_minutes=5
    )
    with pytest.raises(ValueError):
        verify_access_token(
            token, secret="test-secret", now=now + timedelta(minutes=10)
        )


def test_tampered_token_rejected() -> None:
    now = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
    token = create_access_token(
        subject="analyst-ist", secret="test-secret", now=now, ttl_minutes=60
    )
    tampered = token[:-3] + "xxx"
    with pytest.raises(ValueError):
        verify_access_token(tampered, secret="test-secret", now=now)
    with pytest.raises(ValueError):
        verify_access_token(token, secret="other-secret", now=now)
