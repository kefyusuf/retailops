"""Password hashing (PBKDF2 stdlib) and HS256 signed bearer tokens.

No third-party auth/crypto dependency: PBKDF2-HMAC-SHA256 via ``hashlib`` and a
compact JWS (RFC 7515/7519) signed with HMAC-SHA256, verified with
``hmac.compare_digest``. Tokens carry only subject/expiry; authorisation data
(role/regions) is always reloaded from the database per request.
"""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

_ALGORITHM = "pbkdf2_sha256"
_DEFAULT_ITERATIONS = 600_000


def hash_password(password: str, *, iterations: int = _DEFAULT_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "$".join(
        [
            _ALGORITHM,
            str(iterations),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations_s, salt_b64, digest_b64 = stored.split("$", 3)
        if algorithm != _ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations_s)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


@dataclass(frozen=True, slots=True)
class TokenClaims:
    subject: str
    issued_at: datetime
    expires_at: datetime
    jwt_id: str


def create_access_token(
    subject: str,
    secret: str,
    *,
    now: datetime,
    ttl_minutes: int = 60,
) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    expires = now.astimezone(UTC) + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": secrets.token_hex(16),
    }
    signing_input = ".".join(
        [
            _b64url_encode(json.dumps(header, separators=(",", ":")).encode()),
            _b64url_encode(json.dumps(payload, separators=(",", ":")).encode()),
        ]
    )
    signature = hmac.new(
        secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def verify_access_token(token: str, secret: str, *, now: datetime) -> TokenClaims:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("malformed token")
    header_b64, payload_b64, signature_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}"
    expected = hmac.new(
        secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    try:
        provided = _b64url_decode(signature_b64)
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
    except (ValueError, TypeError) as exc:
        raise ValueError("malformed token") from exc
    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise ValueError("unsupported token algorithm")
    if not hmac.compare_digest(expected, provided):
        raise ValueError("invalid token signature")
    if not isinstance(payload, dict):
        raise ValueError("malformed token payload")
    subject = payload.get("sub")
    exp = payload.get("exp")
    iat = payload.get("iat")
    if (
        not isinstance(subject, str)
        or not isinstance(exp, int)
        or not isinstance(iat, int)
    ):
        raise ValueError("missing token claims")
    expires_at = datetime.fromtimestamp(exp, tz=UTC)
    if now.astimezone(UTC) >= expires_at:
        raise ValueError("token expired")
    return TokenClaims(
        subject=subject,
        issued_at=datetime.fromtimestamp(iat, tz=UTC),
        expires_at=expires_at,
        jwt_id=str(payload.get("jti", "")),
    )
