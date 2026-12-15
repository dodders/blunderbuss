from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.queue import MemoryQueue
from app.users import create_user

PASSWORD = "correct horse battery"


@dataclass
class Env:
    client: TestClient
    engine: AsyncEngine
    queue: MemoryQueue

    def seed(self, email: str, role: str = "player", password: str = PASSWORD) -> None:
        factory = async_sessionmaker(self.engine, expire_on_commit=False)

        async def go() -> None:
            async with factory() as s:
                await create_user(s, email, password, role)

        self.client.portal.call(go)  # type: ignore[union-attr]


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite://",
        secret_key="test-secret",
        cookie_secure=False,
        cors_origins=["https://chess.dodders.org"],
    )


@pytest.fixture
def make_env(settings: Settings) -> Iterator[Callable[[], Env]]:
    clients: list[TestClient] = []

    def make() -> Env:
        engine = create_async_engine(
            settings.database_url, poolclass=StaticPool, connect_args={"check_same_thread": False}
        )

        async def ok() -> bool:
            return True

        queue = MemoryQueue()
        app = create_app(
            queue=queue,
            checks={"postgres": ok, "redis": ok},
            settings=settings,
            session_factory=async_sessionmaker(engine, expire_on_commit=False),
        )
        client = TestClient(app)
        client.__enter__()
        clients.append(client)

        async def create() -> None:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        client.portal.call(create)  # type: ignore[union-attr]
        return Env(client, engine, queue)

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def env(make_env: Callable[[], Env]) -> Env:
    return make_env()


@pytest.fixture
async def session_factory(settings: Settings):  # type: ignore[no-untyped-def]
    engine = create_async_engine(
        settings.database_url, poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
