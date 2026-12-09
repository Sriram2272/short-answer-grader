"""Password hashing (bcrypt) and JWT access tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from .errors import AuthenticationFailed

# bcrypt only reads the first 72 bytes; longer passwords are rejected at the schema layer.
BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:BCRYPT_MAX_BYTES], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:BCRYPT_MAX_BYTES], hashed.encode())
    except ValueError:
        return False


def create_access_token(
    subject: str, role: str, secret: str, algorithm: str, minutes: int
) -> tuple[str, int]:
    """Return (token, lifetime in seconds)."""
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "typ": "access",
    }
    return jwt.encode(claims, secret, algorithm=algorithm), minutes * 60


def decode_access_token(token: str, secret: str, algorithm: str) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(
            token, secret, algorithms=[algorithm], options={"require": ["exp", "sub", "role"]}
        )
    except jwt.ExpiredSignatureError as e:
        raise AuthenticationFailed("token expired") from e
    except jwt.InvalidTokenError as e:
        raise AuthenticationFailed("invalid token") from e
    if claims.get("typ") != "access":
        raise AuthenticationFailed("wrong token type")
    return claims
