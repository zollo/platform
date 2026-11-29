"""Domain errors raised by an app's service layer, and their mapping to HTTP.

Services raise these instead of `HTTPException`, so they stay usable outside a request
(CLI commands, Celery tasks). `install_error_handler` turns them into
`{"detail": ...}` responses with the error's status code.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base of every domain error. Subclass it per app (`class NaviError(AppError)`)."""

    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFound(AppError):
    status_code = 404


class Forbidden(AppError):
    status_code = 403


class Conflict(AppError):
    status_code = 409


class Invalid(AppError):
    status_code = 422


class TooLarge(AppError):
    status_code = 413


class Upstream(AppError):
    """Another site the app fetched from failed or sent something unreadable."""

    status_code = 502


def install_error_handler(app: FastAPI) -> None:
    """Map `AppError` and every subclass (the shared ones above and the app's own) to
    `{"detail": ...}` JSON responses on `app`."""

    async def _handle(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, AppError)
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    app.add_exception_handler(AppError, _handle)
