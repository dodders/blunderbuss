"""Incremental sync of linked accounts: on demand (`POST /sync/{provider}`) and nightly
(`python -m app.sync`; `--nightly` loops, waiting for SYNC_HOUR_UTC each day). Runs in the
API or CLI process, never the worker, because the worker has no internet access."""

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .auth import Authed, Db, require_csrf
from .chesscom import ChessComClient
from .config import get_settings
from .importer import store_games, summary
from .lichess import LichessClient
from .models import LinkedAccount, User
from .pgn import ParsedGame, parse_pgn
from .provider import ProviderError
from .queue import JobQueue
from .reviews import queue_reviews
from .secrets import decrypt
from .user_settings import PROVIDERS, load_preferences

router = APIRouter()
FIRST_SYNC_GAMES = 200


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def run_sync(
    session_factory: async_sessionmaker[AsyncSession],
    lichess_factory: Callable[[str | None], LichessClient],
    chesscom_factory: Callable[[], ChessComClient],
    queue: JobQueue,
    user_id: int,
    provider: str,
    secret_key: str,
) -> dict[str, Any]:
    async with session_factory() as db:
        acct = await db.get(LinkedAccount, (user_id, provider))
        user = await db.get(User, user_id)
        if acct is None or user is None:
            raise ProviderError("That account is not linked")
        started = datetime.now(UTC)
        since = _aware(acct.last_synced_at) if acct.last_synced_at else None
        fetched: list[tuple[str, str]]
        if provider == "lichess":
            token = None
            if acct.api_token_enc:
                token = decrypt(secret_key, acct.api_token_enc)
                if token is None:
                    raise ProviderError("The stored Lichess token cannot be read; enter it again")
            found = await lichess_factory(token).fetch_user_games(
                acct.username,
                max_games=FIRST_SYNC_GAMES,
                since_ms=int(since.timestamp() * 1000) if since else None,
            )
            fetched = [(g.id, g.pgn) for g in found]
        else:
            client = chesscom_factory()
            if since:
                games = await client.fetch_since(acct.username, since)
            else:
                games = await client.fetch_recent(acct.username, FIRST_SYNC_GAMES)
            fetched = [(g.id, g.pgn) for g in games]
        parsed: list[ParsedGame] = []
        ids: list[str | None] = []
        failed = 0
        for source_id, text in fetched:
            result = parse_pgn(text)
            parsed += result.games
            ids += [source_id] * len(result.games)
            failed += len(result.errors)
        stored = await store_games(db, user, parsed, provider, ids)
        acct.last_synced_at = started
        await db.commit()
        prefs = await load_preferences(db, user_id)
        queued: list[str] = []
        if prefs.auto_review == "new" and stored.new:
            queued = await queue_reviews(
                db, queue, user_id, [g.id for g in stored.new], prefs.default_preset
            )
        return {
            "imported": len(stored.new),
            "duplicates": stored.duplicates,
            "errors": failed,
            "reviews_queued": len(queued),
            "summary": summary(len(stored.new), stored.duplicates, failed),
        }


async def _job(job_id: str, app: Any, user_id: int, provider: str, lock: asyncio.Lock) -> None:
    queue: JobQueue = app.state.queue
    base = {"user_id": user_id}
    try:
        async with lock:
            await queue.set_state(job_id, {**base, "status": "running"})
            result = await run_sync(
                app.state.session_factory,
                app.state.lichess_factory,
                app.state.chesscom_factory,
                queue,
                user_id,
                provider,
                app.state.settings.secret_key,
            )
        await queue.set_state(job_id, {**base, "status": "done", **result})
    except ProviderError as e:
        await queue.set_state(job_id, {**base, "status": "failed", "error": str(e)})
    except Exception as e:
        await queue.set_state(job_id, {**base, "status": "failed", "error": f"Sync failed: {e}"})


@router.post("/sync/{provider}", status_code=202)
async def sync_now(
    provider: str,
    request: Request,
    background: BackgroundTasks,
    authed: Authed,
    _: Annotated[None, Depends(require_csrf)],
    db: Db,
) -> dict[str, str]:
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    user = authed[0]
    if await db.get(LinkedAccount, (user.id, provider)) is None:
        raise HTTPException(409, "Link your account in settings first")
    app = request.app
    job_id = uuid.uuid4().hex
    await app.state.queue.set_state(job_id, {"user_id": user.id, "status": "queued"})
    locks: defaultdict[int, asyncio.Lock] = app.state.import_locks
    background.add_task(_job, job_id, app, user.id, provider, locks[user.id])
    return {"job_id": job_id}


async def sync_all(
    session_factory: async_sessionmaker[AsyncSession],
    lichess_factory: Callable[[str | None], LichessClient],
    chesscom_factory: Callable[[], ChessComClient],
    queue: JobQueue,
    secret_key: str | None = None,
) -> dict[str, int]:
    """Sync every account with auto_sync on, one at a time. A failure never stops the rest."""
    key = secret_key if secret_key is not None else get_settings().secret_key
    async with session_factory() as db:
        due = [
            (a.user_id, a.provider)
            for a in (
                await db.execute(select(LinkedAccount).where(LinkedAccount.auto_sync.is_(True)))
            ).scalars()
        ]
    synced = failed = 0
    for user_id, provider in due:
        try:
            await run_sync(
                session_factory, lichess_factory, chesscom_factory, queue, user_id, provider, key
            )
            synced += 1
        except Exception:
            failed += 1
    return {"synced": synced, "failed": failed}


def seconds_until_hour(hour: int, now: datetime | None = None) -> float:
    """Seconds until the next `hour`:00 UTC; exactly on the hour waits a full day."""
    now = now or datetime.now(UTC)
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def _sync_once() -> None:
    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import create_async_engine

    from .imports import default_chesscom_factory, default_lichess_factory
    from .queue import RedisQueue

    s = get_settings()
    engine = create_async_engine(s.database_url)
    cache: dict[str, tuple[str, str]] = {}
    result = await sync_all(
        async_sessionmaker(engine, expire_on_commit=False),
        default_lichess_factory,
        lambda: default_chesscom_factory(s.contact_email, cache),
        RedisQueue(Redis.from_url(s.redis_url)),
        s.secret_key,
    )
    await engine.dispose()
    print(f"Synced {result['synced']} accounts, {result['failed']} failed")


async def _nightly(hour: int) -> None:
    while True:
        await asyncio.sleep(seconds_until_hour(hour))
        try:
            await _sync_once()
        except Exception as e:  # keep the loop alive; the next night tries again
            print(f"Nightly sync failed: {e}")


if __name__ == "__main__":
    import os
    import sys

    if "--nightly" in sys.argv:
        asyncio.run(_nightly(int(os.environ.get("SYNC_HOUR_UTC", "3"))))
    else:
        asyncio.run(_sync_once())
