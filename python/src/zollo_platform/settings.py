"""Helpers for each app's pydantic-settings `Settings` class."""

from __future__ import annotations

# Placeholder signing keys shipped in examples; refuse them in production.
PLACEHOLDER_SECRETS = frozenset(
    {"", "change-me", "change-me-to-a-long-random-string", "CHANGE_ME_openssl_rand_hex_32"}
)


def require_real_secret(env: str, secret_key: str) -> None:
    """Raise if production runs with a placeholder `SECRET_KEY`."""
    if env == "production" and secret_key.strip() in PLACEHOLDER_SECRETS:
        raise ValueError("SECRET_KEY must be set to a random value in production")


def split_csv(value: str | None, *, lower: bool = False) -> list[str]:
    """`"a, b,,c"` -> `["a", "b", "c"]`."""
    items = [part.strip() for part in (value or "").split(",")]
    return [item.lower() if lower else item for item in items if item]
