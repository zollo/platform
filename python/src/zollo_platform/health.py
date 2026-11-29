"""Liveness and readiness probes, the same in every app.

    app.include_router(health_router(get_db, env=settings.env), prefix="/api")

`GET /health` (operation `health`) never touches a dependency; `GET /health/ready`
(operation `readiness`) runs `SELECT 1` and answers 503 when the database is down.
Apps with more dependencies (Redis) pass `checks`, named async callables returning bool.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def health_router(
    get_db: Callable[[], AsyncGenerator[AsyncSession, None]],
    *,
    env: str,
    checks: dict[str, Callable[[], Awaitable[bool]]] | None = None,
    tags: list[str] | None = None,
) -> APIRouter:
    router = APIRouter(tags=["health"] if tags is None else tags)
    extra = dict(checks or {})

    @router.get("/health", operation_id="health")
    async def health() -> dict:
        """Liveness — always cheap, no dependencies."""
        return {"status": "ok", "env": env}

    @router.get("/health/ready", operation_id="readiness")
    async def readiness(response: Response, db: AsyncSession = Depends(get_db)) -> dict:
        """Readiness — checks the database; 503 when it is unreachable."""
        result: dict[str, bool] = {}
        try:
            await db.execute(text("SELECT 1"))
            result["database"] = True
        except Exception:
            result["database"] = False
        for name, check in extra.items():
            try:
                result[name] = bool(await check())
            except Exception:
                result[name] = False
        if not all(result.values()):
            response.status_code = 503
        return result

    return router
