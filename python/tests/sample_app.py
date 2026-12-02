"""A tiny app built only from zollo_platform pieces, used by the tests."""

from __future__ import annotations

import os
import tempfile
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import jwt
from fastapi import APIRouter, Depends, FastAPI, File, Form, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import Boolean, String, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from zollo_platform.auth import BearerAuth
from zollo_platform.db import Database
from zollo_platform.errors import AppError, NotFound, install_error_handler
from zollo_platform.health import health_router
from zollo_platform.mcp import OpenAPIMCP
from zollo_platform.models import TimestampMixin, UUIDMixin
from zollo_platform.observability import install_observability
from zollo_platform.security import ApiKeys, TokenIssuer

DB_DIR = tempfile.mkdtemp(prefix="zollo-platform-test-")
database = Database(os.environ.get("ZP_TEST_DATABASE_URL", f"sqlite+aiosqlite:///{DB_DIR}/t.db"))
tokens = TokenIssuer("test-secret-key-that-is-long-enough-for-hs256")
api_keys = ApiKeys("smp_")


class SampleError(AppError):
    pass


class Base(DeclarativeBase):
    pass


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(200), unique=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    key_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


async def resolve_token(db: AsyncSession, token: str) -> User | None:
    if api_keys.is_key(token):
        return (
            await db.execute(select(User).where(User.key_hash == api_keys.hash(token)))
        ).scalar_one_or_none()
    try:
        sub = tokens.decode(token)["sub"]
    except jwt.PyJWTError:
        return None
    return await db.get(User, uuid.UUID(sub))


async def resolve_user(token: str) -> User | None:
    async with database.sessions() as db:
        return await resolve_token(db, token)


auth = BearerAuth(
    get_db=database.get_db,
    resolve_token=resolve_token,
    is_api_key=api_keys.is_key,
    description="A session token or an API key (smp_…).",
)


class Note(BaseModel):
    title: str
    body: str = ""
    tag: str | None = None


router = APIRouter(prefix="/api")


@router.get("/me", operation_id="whoami")
async def whoami(user: User = Depends(auth.get_current_user)) -> dict:
    """Who the caller is."""
    return {"email": user.email}


@router.post("/notes", operation_id="create_note", status_code=201)
async def create_note(note: Note, user: User = Depends(auth.get_current_user)) -> Note:
    """Echo a note back."""
    return note


@router.get("/notes/{note_id}", operation_id="get_note")
async def get_note(note_id: int, _: User = Depends(auth.get_current_user)) -> Note:
    """Read a note; only note 1 exists."""
    if note_id != 1:
        raise NotFound("Note not found")
    return Note(title="one")


@router.post("/upload", operation_id="upload_file")
async def upload_file(
    file: UploadFile = File(...), label: str = Form(""), _: User = Depends(auth.get_current_user)
) -> dict:
    """Store a file (just reports its size)."""
    return {"size": len(await file.read()), "label": label}


@router.post("/keys", operation_id="create_key")
async def create_key(
    user: User = Depends(auth.get_session_user), db: AsyncSession = Depends(database.get_db)
) -> dict:
    """Mint an API key (session only)."""
    key = api_keys.generate()
    row = await db.get(User, user.id)
    row.key_hash = api_keys.hash(key)
    await db.commit()
    return {"key": key}


@router.get("/admin/stats", operation_id="admin_stats")
async def admin_stats(_: User = Depends(auth.get_admin_user)) -> dict:
    """Admins only."""
    return {"users": 1}


@router.get("/notes/latest/maybe", operation_id="maybe_note")
async def maybe_note(empty: bool = False, _: User = Depends(auth.get_current_user)) -> Note | None:
    """An optional model: the tool wraps it in `result`."""
    return None if empty else Note(title="latest")


@router.get("/text", operation_id="get_text")
async def get_text(_: User = Depends(auth.get_current_user)) -> PlainTextResponse:
    """Not JSON."""
    return PlainTextResponse("plain")


@router.get("/bug", operation_id="bug")
async def bug(_: User = Depends(auth.get_current_user)) -> dict:
    """An unhandled exception."""
    raise RuntimeError("bug")


@router.get("/boom", operation_id="boom")
async def boom() -> dict:
    """Always fails with a domain error."""
    raise SampleError("nope")


# Routers nested two deep, as the apps do (api_router → feature router).
nested = APIRouter(prefix="/deep")


@nested.get("/items/{item_id}", operation_id="get_item")
async def get_item(item_id: int, _: User = Depends(auth.get_current_user)) -> dict:
    """A route behind two router prefixes."""
    return {"id": item_id}


router.include_router(nested)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp.lifespan():
        yield


app = FastAPI(title="Sample", version="1.2.3", lifespan=lifespan)
install_observability(app, service="sample")
install_error_handler(app)
app.include_router(health_router(database.get_db, env="test"), prefix="/api")
app.include_router(router)
mcp = OpenAPIMCP(
    app,
    name="sample",
    title="Sample",
    version="1.2.3",
    instructions="Test server.",
    resolve_user=resolve_user,
    unauthorized_detail="An API key is required.",
    excluded={
        "health": "Probe.",
        "readiness": "Probe.",
        "create_key": "Keys can't mint keys.",
        "boom": "Test.",
    },
)
mcp.mount()
