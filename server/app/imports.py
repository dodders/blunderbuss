"""Imports from Lichess (and later Chess.com). They run in the API process, not the worker:
the worker has no internet access. Progress and the result are published as job state, so the
same SSE endpoint as reviews serves them."""

import asyncio
import re
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .auth import Authed, require_csrf
from .chesscom import ChessComClient, parse_game_url
from .importer import ImportConflict, store_games, summary
from .lichess import LichessClient, parse_game_ref
from .models import User
from .pgn import ParsedGame, parse_pgn
from .provider import ProviderError
from .queue import JobQueue

router = APIRouter()
_USERNAME = re.compile(r"^[A-Za-z0-9_-]{2,30}$")


def default_chesscom_factory(
    contact: str | None, cache: dict[str, tuple[str, str]]
) -> ChessComClient:
    return ChessComClient(httpx.AsyncClient(timeout=30), contact=contact, cache=cache)


def default_lichess_factory(token: str | None) -> LichessClient:
    return LichessClient(httpx.AsyncClient(timeout=30), token=token)


class LichessImport(BaseModel):
    game: str | None = None  # game URL or 8-character id
    username: str | None = None
    max: int = Field(default=20, ge=1, le=200)
    since: int | None = None  # epoch milliseconds
    until: int | None = None
    perf_type: str | None = Field(default=None, pattern=r"^[a-z]{3,20}$")
    rated: bool | None = None

    @model_validator(mode="after")
    def _one_target(self) -> "LichessImport":
        if (self.game is None) == (self.username is None):
            raise ValueError("give either a game URL/id or a username")
        if self.game is not None and parse_game_ref(self.game) is None:
            raise ValueError("that is not a Lichess game URL or id")
        if self.username is not None and not _USERNAME.match(self.username):
            raise ValueError("invalid Lichess username")
        return self


async def _run(
    job_id: str,
    user_id: int,
    fetch: Callable[[], Any],
    source: str,
    queue: JobQueue,
    session_factory: async_sessionmaker[AsyncSession],
    lock: asyncio.Lock,
) -> None:
    base = {"user_id": user_id}
    try:
        async with lock:  # one import at a time per user
            await queue.set_state(job_id, {**base, "status": "running"})
            fetched: list[tuple[str, str]] = await fetch()
            parsed: list[ParsedGame] = []
            ids: list[str | None] = []
            errors: list[dict[str, Any]] = []
            for number, (source_id, text) in enumerate(fetched, start=1):
                result = parse_pgn(text)
                for g in result.games:
                    parsed.append(g)
                    ids.append(source_id)
                errors += [{**asdict(e), "source_game_id": source_id} for e in result.errors]
                if not result.games and not result.errors:
                    errors.append({"game_number": number, "source_game_id": source_id})
            async with session_factory() as db:
                user = await db.get(User, user_id)
                assert user is not None
                stored = await store_games(db, user, parsed, source, ids)
        await queue.set_state(
            job_id,
            {
                **base,
                "status": "done",
                "imported": len(stored.new),
                "duplicates": stored.duplicates,
                "errors": errors,
                "summary": summary(len(stored.new), stored.duplicates, len(errors)),
            },
        )
    except ProviderError as e:
        await queue.set_state(job_id, {**base, "status": "failed", "error": str(e)})
    except ImportConflict:
        await queue.set_state(
            job_id, {**base, "status": "failed", "error": "Another import was saving; try again"}
        )
    except Exception as e:
        await queue.set_state(job_id, {**base, "status": "failed", "error": f"Import failed: {e}"})


@router.post("/imports/lichess", status_code=202)
async def import_lichess(
    body: LichessImport,
    request: Request,
    background: BackgroundTasks,
    authed: Authed,
    _: Annotated[None, Depends(require_csrf)],
) -> dict[str, str]:
    app = request.app
    user = authed[0]
    client: LichessClient = app.state.lichess_factory(None)

    async def fetch() -> list[tuple[str, str]]:
        if body.game is not None:
            game_id = parse_game_ref(body.game)
            assert game_id is not None
            return [(game_id, await client.fetch_game(game_id))]
        assert body.username is not None
        found = await client.fetch_user_games(
            body.username,
            max_games=body.max,
            since_ms=body.since,
            until_ms=body.until,
            perf_type=body.perf_type,
            rated=body.rated,
        )
        return [(g.id, g.pgn) for g in found]

    job_id = uuid.uuid4().hex
    queue: JobQueue = app.state.queue
    await queue.set_state(job_id, {"user_id": user.id, "status": "queued"})
    locks: defaultdict[int, asyncio.Lock] = app.state.import_locks
    background.add_task(
        _run, job_id, user.id, fetch, "lichess", queue, app.state.session_factory, locks[user.id]
    )
    return {"job_id": job_id}


class ChessComImport(BaseModel):
    username: str
    game: str | None = None  # game URL; needs the player's username (the PubAPI has no game lookup)
    month: str | None = Field(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    max: int = Field(default=20, ge=1, le=200)
    time_class: str | None = Field(default=None, pattern=r"^[a-z]{3,20}$")
    rated: bool | None = None

    @model_validator(mode="after")
    def _check(self) -> "ChessComImport":
        if not _USERNAME.match(self.username):
            raise ValueError("invalid Chess.com username")
        if self.game is not None and parse_game_url(self.game) is None:
            raise ValueError("that is not a Chess.com game URL")
        return self


@router.post("/imports/chesscom", status_code=202)
async def import_chesscom(
    body: ChessComImport,
    request: Request,
    background: BackgroundTasks,
    authed: Authed,
    _: Annotated[None, Depends(require_csrf)],
) -> dict[str, str]:
    app = request.app
    user = authed[0]
    client: ChessComClient = app.state.chesscom_factory()

    async def fetch() -> list[tuple[str, str]]:
        if body.game is not None:
            game_id = parse_game_url(body.game)
            assert game_id is not None
            found = await client.find_game(body.username, game_id, body.month)
            return [(found.id, found.pgn)]
        recent = await client.fetch_recent(
            body.username, body.max, time_class=body.time_class, rated=body.rated
        )
        return [(g.id, g.pgn) for g in recent]

    job_id = uuid.uuid4().hex
    queue: JobQueue = app.state.queue
    await queue.set_state(job_id, {"user_id": user.id, "status": "queued"})
    locks: defaultdict[int, asyncio.Lock] = app.state.import_locks
    background.add_task(
        _run, job_id, user.id, fetch, "chesscom", queue, app.state.session_factory, locks[user.id]
    )
    return {"job_id": job_id}
