"""Password hashing (argon2) and JWT access/refresh tokens."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

TokenType = Literal["access", "refresh"]
_hasher = PasswordHasher()
_ALG = "HS256"
# Verifying against a dummy hash keeps login time the same whether or not the email exists.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def create_token(user_id: uuid.UUID, role: str, typ: TokenType) -> tuple[str, int]:
    s = get_settings()
    ttl = (
        timedelta(minutes=s.access_token_minutes)
        if typ == "access"
        else timedelta(days=s.refresh_token_days)
    )
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "typ": typ,
        "iat": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm=_ALG), int(
        ttl.total_seconds()
    )


def decode_token(token: str, typ: TokenType) -> dict[str, Any]:
    """Raises jwt.InvalidTokenError on a bad, expired or wrong-type token."""
    payload: dict[str, Any] = jwt.decode(
        token,
        get_settings().jwt_secret.get_secret_value(),
        algorithms=[_ALG],
        options={"require": ["sub", "exp", "typ"]},
    )
    if payload.get("typ") != typ:
        raise jwt.InvalidTokenError("wrong token type")
    return payload
