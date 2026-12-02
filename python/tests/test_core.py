from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

import jwt
import pytest

from tests.sample_app import database
from zollo_platform.secretbox import SecretBox
from zollo_platform.security import ApiKeys, TokenIssuer, hash_password, verify_password
from zollo_platform.settings import require_real_secret, split_csv


def test_passwords_hash_and_verify_past_72_bytes():
    long = "x" * 100
    hashed = hash_password(long)
    assert verify_password(long, hashed)
    assert verify_password("x" * 72, hashed)  # bcrypt only sees 72 bytes
    assert not verify_password("y", hashed)
    assert not verify_password("x", None)
    assert not verify_password("x", "not-a-hash")


def test_tokens_round_trip_and_expire():
    issuer = TokenIssuer("k" * 32)
    claims = issuer.decode(issuer.create("abc", {"typ": "guest"}))
    assert claims["sub"] == "abc" and claims["typ"] == "guest"
    expired = issuer.create("abc", expires_in=timedelta(seconds=-60))
    with pytest.raises(jwt.ExpiredSignatureError):
        issuer.decode(expired)
    with pytest.raises(jwt.InvalidSignatureError):
        TokenIssuer("other" * 8).decode(issuer.create("abc"))


def test_tokens_tolerate_clock_skew():
    issuer = TokenIssuer("k" * 32)
    # Minted on a replica whose clock runs 5 s ahead: `iat` is in the future here.
    ahead = jwt.encode(
        {"sub": "abc", "iat": int(time.time()) + 5, "exp": int(time.time()) + 3600},
        "k" * 32,
        algorithm="HS256",
    )
    assert issuer.decode(ahead)["sub"] == "abc"
    # Just expired, within the leeway, still accepted; well past it, refused.
    assert issuer.decode(issuer.create("abc", expires_in=timedelta(seconds=-5)))
    with pytest.raises(jwt.ExpiredSignatureError):
        TokenIssuer("k" * 32, leeway_seconds=0).decode(issuer.create("abc", expires_in=timedelta(seconds=-5)))


def test_api_keys():
    keys = ApiKeys("navi_")
    key = keys.generate()
    assert key.startswith("navi_") and len(key) > 40
    assert keys.is_key(key) and not keys.is_key("eyJhbGciOi")
    assert len(keys.hash(key)) == 64 and keys.hash(key) == keys.hash(key)
    with pytest.raises(ValueError):
        ApiKeys("navi")


def test_secretbox_keeps_existing_derivation():
    box = SecretBox("s3cret", context="tabula-secret")
    token = box.encrypt("hello")
    assert box.decrypt(token) == "hello"
    assert SecretBox("other", context="tabula-secret").decrypt(token) is None
    assert box.decrypt(None) is None
    # Same key as the apps' own _fernet(): sha256(f"{context}:{secret}").
    import base64
    import hashlib

    from cryptography.fernet import Fernet

    legacy = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"tabula-secret:s3cret").digest()))
    assert box.decrypt(legacy.encrypt(b"from-app").decode()) == "from-app"


def test_settings_helpers():
    assert split_csv(" a, B,,c ") == ["a", "B", "c"]
    assert split_csv("A,b", lower=True) == ["a", "b"]
    assert split_csv(None) == []
    require_real_secret("development", "change-me")
    with pytest.raises(ValueError):
        require_real_secret("production", "change-me")


def test_worker_engine_is_separate_and_null_pooled():
    engine = database.worker_engine()
    assert engine is not database.engine
    assert type(engine.pool).__name__ == "NullPool"
    asyncio.run(engine.dispose())


def test_redaction_filter():
    from zollo_platform.observability import RedactQueryParams

    record = logging.makeLogRecord(
        {"msg": '%s "%s"', "args": ("1.2.3.4", "GET /mcp?key=navi_secret&x=1 HTTP/1.1")}
    )
    RedactQueryParams(("key",)).filter(record)
    assert "navi_secret" not in record.getMessage()
    assert "key=[redacted]&x=1" in record.getMessage()
