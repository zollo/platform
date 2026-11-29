"""Bearer-token authentication dependencies.

    auth = BearerAuth(
        get_db=get_db,
        resolve_token=user_service.resolve_token,   # (db, token) -> user | None
        is_api_key=api_keys.is_key,
        description="A session token from POST /api/auth/login, or a personal API key (navi_…).",
    )
    get_current_user = auth.get_current_user

`resolve_token` must accept both session JWTs and API keys and return None for
anything invalid, expired or belonging to an inactive user.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

ResolveToken = Callable[[AsyncSession, str], Awaitable[Any | None]]


def credentials_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


class BearerAuth:
    """The four standard auth dependencies for one app."""

    def __init__(
        self,
        *,
        get_db: Callable[[], AsyncGenerator[AsyncSession, None]],
        resolve_token: ResolveToken,
        is_api_key: Callable[[str], bool],
        description: str,
        is_admin: Callable[[Any], bool] = lambda user: bool(getattr(user, "is_admin", False)),
    ) -> None:
        self.scheme = HTTPBearer(auto_error=False, description=description)
        scheme = self.scheme

        async def get_current_user(
            creds: HTTPAuthorizationCredentials | None = Depends(scheme),
            db: AsyncSession = Depends(get_db),
        ) -> Any:
            if creds is None or not creds.credentials:
                raise credentials_error()
            user = await resolve_token(db, creds.credentials)
            if user is None:
                raise credentials_error()
            return user

        async def get_session_user(
            creds: HTTPAuthorizationCredentials | None = Depends(scheme),
            user: Any = Depends(get_current_user),
        ) -> Any:
            """The caller, signed in with a session. API keys are refused, so a leaked
            key can't mint more keys or change the account's password."""
            if creds is not None and is_api_key(creds.credentials):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Sign in with your password to do this; API keys can't",
                )
            return user

        async def get_optional_user(
            creds: HTTPAuthorizationCredentials | None = Depends(scheme),
            db: AsyncSession = Depends(get_db),
        ) -> Any | None:
            """The caller if a valid bearer token was sent, else None."""
            if creds is None or not creds.credentials:
                return None
            return await resolve_token(db, creds.credentials)

        async def get_admin_user(user: Any = Depends(get_current_user)) -> Any:
            if not is_admin(user):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admins only")
            return user

        self.get_current_user = get_current_user
        self.get_session_user = get_session_user
        self.get_optional_user = get_optional_user
        self.get_admin_user = get_admin_user
