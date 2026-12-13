import asyncio
from collections.abc import Awaitable, Callable, Mapping

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

Check = Callable[[], Awaitable[bool]]
CHECK_TIMEOUT_S = 2.0


def postgres_check(url: str) -> Check:
    engine = create_async_engine(url, pool_pre_ping=True)

    async def check() -> bool:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    return check


def redis_check(url: str) -> Check:
    client = Redis.from_url(url)

    async def check() -> bool:
        return bool(await client.ping())

    return check


async def _run(check: Check) -> str:
    try:
        ok = await asyncio.wait_for(check(), CHECK_TIMEOUT_S)
    except Exception:
        return "down"
    return "ok" if ok else "down"


async def run_checks(checks: Mapping[str, Check]) -> dict[str, str]:
    names = list(checks)
    results = await asyncio.gather(*(_run(checks[n]) for n in names))
    return dict(zip(names, results, strict=True))


router = APIRouter()


@router.get("/health")
async def health(request: Request) -> JSONResponse:
    checks = await run_checks(request.app.state.checks)
    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ok" if healthy else "degraded", "checks": checks},
        status_code=200 if healthy else 503,
    )
