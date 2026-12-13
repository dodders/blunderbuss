from collections.abc import Mapping

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .health import Check, postgres_check, redis_check
from .health import router as health_router


def create_app(checks: Mapping[str, Check] | None = None) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Blunderbuss", version=__version__, openapi_url="/api/v1/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.checks = (
        dict(checks)
        if checks is not None
        else {
            "postgres": postgres_check(settings.database_url),
            "redis": redis_check(settings.redis_url),
        }
    )
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(health_router)  # unversioned alias for container probes
    return app


app = create_app()
