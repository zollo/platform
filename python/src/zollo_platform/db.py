"""Async database engine, sessions and the FastAPI session dependency.

    database = Database(settings.database_url, null_pool=settings.db_null_pool)
    engine, AsyncSessionLocal, get_db = database.engine, database.sessions, database.get_db

The declarative `Base` stays in each app, so every app owns its own metadata.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


def _engine(url: str, null_pool: bool, **kwargs: Any) -> AsyncEngine:
    # NullPool for tests and SQLite: async connections are bound to the event loop that
    # opened them, and test clients (and Celery tasks) run on loops of their own.
    if null_pool or url.startswith("sqlite"):
        kwargs["poolclass"] = NullPool
    return create_async_engine(url, echo=False, pool_pre_ping=True, **kwargs)


def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


class Database:
    """One app's engine and session factory."""

    def __init__(self, url: str, *, null_pool: bool = False, **engine_kwargs: Any) -> None:
        self.url = url
        self._engine_kwargs = engine_kwargs
        self.engine = _engine(url, null_pool, **engine_kwargs)
        self.sessions = session_factory(self.engine)

    async def get_db(self) -> AsyncGenerator[AsyncSession, None]:
        """FastAPI dependency yielding a session; rolls back if the request fails."""
        async with self.sessions() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    def worker_engine(self) -> AsyncEngine:
        """A fresh NullPool engine for one Celery task run (each runs its own
        `asyncio.run`); dispose it when the task ends."""
        return _engine(self.url, True, **self._engine_kwargs)
