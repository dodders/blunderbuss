"""Review worker: takes jobs off the queue and runs Stockfish, one game at a time.

Run with `python -m app.worker`. The worker needs Postgres and Redis only; it never calls out
to the internet.
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import Settings, get_settings
from .engine import PRESET_DEPTH, DbCache, StockfishEngine, cached_analyser
from .evals import Analyser
from .models import Game, Review
from .openings import is_book
from .queue import Job, JobQueue, RedisQueue
from .review import review_game
from .review_store import save_review

log = logging.getLogger("worker")


async def process_job(
    job: Job,
    queue: JobQueue,
    session_factory: async_sessionmaker[AsyncSession],
    analyse: Analyser,
    engine_version: str,
) -> None:
    def state(status: str, **extra: Any) -> dict[str, Any]:
        return {
            "status": status,
            "review_id": job.review_id,
            "user_id": job.user_id,
            "ply": 0,
            "total": 0,
            **extra,
        }

    await queue.set_state(job.id, state("running"))
    try:
        async with session_factory() as db:
            review = await db.get(Review, job.review_id)
            game = await db.get(Game, job.game_id)
            if review is None or game is None:
                raise LookupError("review or game no longer exists")
            review.status = "running"
            await db.commit()

            async def progress(done: int, total: int) -> None:
                await queue.set_state(job.id, state("running", ply=done, total=total))

            result = await review_game(game.pgn, analyse, is_book=is_book, on_progress=progress)
            await save_review(db, game.id, job.preset, engine_version, result, review=review)
        await queue.set_state(
            job.id, state("done", ply=len(result.moves) + 1, total=len(result.moves) + 1)
        )
    except Exception as e:
        log.exception("review job %s failed", job.id)
        async with session_factory() as db:
            review = await db.get(Review, job.review_id)
            if review is not None:
                review.status = "failed"
                await db.commit()
        await queue.set_state(job.id, state("failed", error=str(e) or type(e).__name__))


async def run_worker(settings: Settings, stop: Callable[[], bool] = lambda: False) -> None:
    from redis.asyncio import Redis

    engine = await StockfishEngine.start(
        threads=settings.engine_threads, hash_mb=settings.engine_hash_mb
    )
    db_engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    queue = RedisQueue(Redis.from_url(settings.redis_url))
    cache = DbCache(factory)
    log.info("worker ready: %s", engine.version)
    try:
        while not stop():
            job = await queue.dequeue(timeout=5)
            if job is None:
                continue
            analyse = cached_analyser(engine, cache, PRESET_DEPTH[job.preset])
            await process_job(job, queue, factory, analyse, engine.version)
    finally:
        await engine.close()
        await db_engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker(get_settings()))
