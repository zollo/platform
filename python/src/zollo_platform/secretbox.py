"""Encrypt credentials an admin saves in the database (needs the `crypto` extra).

The Fernet key is SHA-256 of `"<context>:<SECRET_KEY>"`, so no second secret is needed.
Rotating `SECRET_KEY` makes saved values unreadable: `decrypt` then returns None and the
caller falls back. Each app keeps the context it already uses (`azuregos-secret`,
`coterie-at-rest`, `tabula-secret`) so existing rows stay readable.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken


class SecretBox:
    def __init__(self, secret_key: str, *, context: str) -> None:
        digest = hashlib.sha256(f"{context}:{secret_key}".encode()).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(digest))

    def encrypt(self, plain: str) -> str:
        return self._fernet.encrypt(plain.encode()).decode()

    def decrypt(self, token: str | None) -> str | None:
        if not token:
            return None
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken:
            return None
