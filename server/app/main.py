import asyncio
from collections import defaultdict
from collections.abc import Mapping

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from . import __version__
from .auth import LoginLimiter
from .auth import router as auth_router
from .config import Settings, get_settings
from .games import router as games_router
from .health import Check, postgres_check, redis_check
from .health import router as health_router
from .imports import default_chesscom_factory, default_lichess_factory
from .imports import router as imports_router
from .library import router as library_router
from .queue import JobQueue, RedisQueue
from .reviews import router as reviews_router
from .sharing import router as sharing_router
from .sync import router as sync_router
from .user_settings import router as settings_router


def create_app(
    checks: Mapping[str, Check] | None = None,
    settings: Settings | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    queue: JobQueue | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Blunderbuss", version=__version__, openapi_url="/api/v1/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    app.state.settings = settings
    app.state.session_factory = session_factory or async_sessionmaker(
        create_async_engine(settings.database_url, pool_pre_ping=True), expire_on_commit=False
    )
    app.state.queue = queue or RedisQueue(Redis.from_url(settings.redis_url))
    app.state.lichess_factory = default_lichess_factory
    chesscom_cache: dict[str, tuple[str, str]] = {}  # ETag cache shared by all imports
    app.state.chesscom_factory = lambda: default_chesscom_factory(
        settings.contact_email, chesscom_cache
    )
    app.state.import_locks = defaultdict(asyncio.Lock)
    app.state.limiter = LoginLimiter(settings.login_max_failures, settings.login_window_s)
    app.state.checks = (
        dict(checks)
        if checks is not None
        else {
            "postgres": postgres_check(settings.database_url),
            "redis": redis_check(settings.redis_url),
        }
    )
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(games_router, prefix="/api/v1")
    app.include_router(library_router, prefix="/api/v1")
    app.include_router(sharing_router, prefix="/api/v1")
    app.include_router(reviews_router, prefix="/api/v1")
    app.include_router(imports_router, prefix="/api/v1")
    app.include_router(settings_router, prefix="/api/v1")
    app.include_router(sync_router, prefix="/api/v1")
    app.include_router(health_router)  # unversioned alias for container probes
    return app


app = create_app()
