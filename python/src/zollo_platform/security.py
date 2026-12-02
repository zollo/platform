"""Passwords, session JWTs and personal API keys."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt


def hash_password(password: str) -> str:
    # bcrypt only looks at the first 72 bytes; truncate explicitly (bcrypt>=5 raises).
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode()[:72], hashed.encode())
    except ValueError:
        return False


class TokenIssuer:
    """Signs and checks session JWTs."""

    def __init__(
        self,
        secret_key: str,
        *,
        algorithm: str = "HS256",
        expire_minutes: int = 1440,
        leeway_seconds: int = 10,
    ):
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.expire_minutes = expire_minutes
        # Clock skew allowed between replicas: PyJWT >= 2.10 rejects an `iat` in the
        # future, so a token minted on a pod whose clock runs ahead would 401 elsewhere.
        self.leeway_seconds = leeway_seconds

    def create(
        self,
        subject: str | uuid.UUID,
        extra: dict[str, Any] | None = None,
        *,
        expires_in: timedelta | None = None,
    ) -> str:
        now = datetime.now(UTC)
        payload: dict[str, Any] = {
            "sub": str(subject),
            "iat": now,
            "exp": now + (expires_in or timedelta(minutes=self.expire_minutes)),
        }
        if extra:
            payload.update(extra)
        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

    def decode(self, token: str) -> dict[str, Any]:
        """The token's claims; raises `jwt.PyJWTError` if it is invalid or expired."""
        return jwt.decode(token, self.secret_key, algorithms=[self.algorithm], leeway=self.leeway_seconds)


class ApiKeys:
    """Personal API keys: `<prefix>` + 32 random bytes, stored as SHA-256.

    The prefix (e.g. `navi_`) makes keys easy to spot and impossible to confuse with a
    session JWT. Keys are long and random, so a slow hash would add nothing.
    """

    def __init__(self, prefix: str) -> None:
        if not prefix.endswith("_"):
            raise ValueError("API key prefixes end with '_', e.g. 'navi_'")
        self.prefix = prefix

    def generate(self) -> str:
        return self.prefix + secrets.token_urlsafe(32)

    @staticmethod
    def hash(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()

    def is_key(self, token: str) -> bool:
        return token.startswith(self.prefix)
