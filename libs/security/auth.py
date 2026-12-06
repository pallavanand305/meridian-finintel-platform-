"""Authentication primitives: short-lived JWTs, hashed passwords and API keys."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Any

import jwt

from libs.common.config import get_settings
from libs.common.errors import AuthorizationError
from libs.common.ids import utcnow

API_KEY_PREFIX = "mfi_"
_PBKDF2_ROUNDS = 260_000


def _pepper() -> bytes:
    return get_settings().secret_key.encode("utf-8")


# ----------------------------- passwords -----------------------------------
def hash_password(password: str, *, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), (salt + _pepper().decode()).encode(), _PBKDF2_ROUNDS
    )
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt, digest = encoded.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    expected = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), (salt + _pepper().decode()).encode(), int(rounds)
    ).hex()
    return hmac.compare_digest(expected, digest)


# ------------------------------- JWT ---------------------------------------
def create_access_token(
    subject: str,
    *,
    tenant_id: str,
    role: str,
    scopes: list[str] | None = None,
    expires_minutes: int | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    settings = get_settings()
    now = utcnow()
    expires = now + timedelta(minutes=expires_minutes or settings.jwt_expires_minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "scopes": scopes or [],
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
        "typ": "access",
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthorizationError("token expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthorizationError("invalid token") from exc


# ------------------------------ API keys -----------------------------------
def generate_api_key() -> tuple[str, str]:
    """Return (plaintext_key, hash). Plaintext is shown once and never stored."""
    raw = API_KEY_PREFIX + secrets.token_urlsafe(32)
    return raw, hash_api_key(raw)


def hash_api_key(raw: str) -> str:
    return hmac.new(_pepper(), raw.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_api_key(raw: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_api_key(raw), expected_hash)
