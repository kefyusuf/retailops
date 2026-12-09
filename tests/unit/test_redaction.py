"""Log/detail redaction (M4.3 RED, T08)."""

from retailops.infrastructure.redaction import redact, redact_text


def test_redact_nested_secret_keys() -> None:
    payload = {
        "user": "analyst-ist",
        "password": "hunter2",
        "nested": {"api_key": "sk-test-123", "note": "ok"},
        "items": [{"authorization": "Bearer abc.def.ghi"}],
    }
    cleaned = redact(payload)
    assert cleaned["user"] == "analyst-ist"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["items"][0]["authorization"] == "[REDACTED]"
    assert payload["password"] == "hunter2"  # input untouched


def test_redact_text_masks_bearer_and_dsn_passwords() -> None:
    line = "connect postgresql://retailops:s3cr3t@db:5432/app Bearer abc.def.ghi failed"
    cleaned = redact_text(line)
    assert "s3cr3t" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "postgresql://retailops:[REDACTED]@db:5432/app" in cleaned
