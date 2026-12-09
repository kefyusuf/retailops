"""Secret redaction for logs, findings and error details (THREAT T08).

Sensitive keys are masked recursively; free text masks bearer tokens,
DSN passwords and provider-style keys. Originals are never mutated.
"""

import re
from typing import Any

REDACTED = "[REDACTED]"
_SENSITIVE_PARTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "database_url",
)

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"']+", re.IGNORECASE)
_DSN_RE = re.compile(r"([a-z][a-z0-9+.-]*://[^:\s/@\"]+:)([^@\s/\"]+)(@)")
_PROVIDER_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def redact_text(text: str) -> str:
    text = _BEARER_RE.sub(r"\1[REDACTED]", text)
    text = _DSN_RE.sub(r"\1[REDACTED]\3", text)
    text = _PROVIDER_KEY_RE.sub("[REDACTED]", text)
    return text


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_PARTS)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: (REDACTED if _is_sensitive(str(key)) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
