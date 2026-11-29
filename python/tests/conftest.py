from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from tests.sample_app import Base, User, app, database, tokens


async def _reset() -> tuple[str, str]:
    async with database.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with database.sessions() as db:
        alice = User(email="alice@example.com")
        admin = User(email="admin@example.com", is_admin=True)
        db.add_all([alice, admin])
        await db.commit()
        return str(alice.id), str(admin.id)


@pytest.fixture
def client():
    alice, admin = asyncio.run(_reset())
    with TestClient(app) as c:
        c.alice = {"Authorization": f"Bearer {tokens.create(alice)}"}
        c.admin = {"Authorization": f"Bearer {tokens.create(admin)}"}
        yield c
