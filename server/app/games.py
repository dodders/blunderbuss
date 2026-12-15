from dataclasses import asdict
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from .auth import Authed, Db, require_csrf
from .models import Game, User
from .pgn import MAX_BYTES, ParsedGame, PgnLimitError, parse_pgn

router = APIRouter()


class GameSummary(BaseModel):
    id: int
    source: str
    white: str
    black: str
    white_elo: int | None
    black_elo: int | None
    result: str
    time_control: str | None
    eco: str | None
    opening: str | None
    played_at: date | None
    tags: list[str]


class GameDetail(GameSummary):
    pgn: str
    note: str


class GameList(BaseModel):
    items: list[GameSummary]


def _new_game(user: User, g: ParsedGame) -> Game:
    return Game(
        user_id=user.id,
        source="pgn",
        pgn=g.pgn,
        white=g.white[:128],
        black=g.black[:128],
        white_elo=g.white_elo,
        black_elo=g.black_elo,
        result=g.result[:16],
        time_control=g.time_control[:32] if g.time_control else None,
        eco=g.eco[:8] if g.eco else None,
        opening=g.opening[:128] if g.opening else None,
        played_at=g.played_at,
        dedupe_hash=g.dedupe_hash,
        tags=[],
        note="",
    )


async def _read_input(request: Request) -> str:
    """PGN text from a multipart upload (`file`), a form field (`text`) or JSON `{"text": ...}`."""
    ctype = request.headers.get("content-type", "")
    try:
        if ctype.startswith("application/json"):
            body: Any = await request.json()
            text = body.get("text", "") if isinstance(body, dict) else ""
            return text if isinstance(text, str) else ""
        form = await request.form(max_part_size=MAX_BYTES + 1)
    except Exception:
        raise HTTPException(400, "Send PGN as a file, a `text` field, or JSON") from None
    upload = form.get("file")
    if isinstance(upload, UploadFile):
        data = await upload.read(MAX_BYTES + 1)
        return data.decode("utf-8", errors="replace")
    text = form.get("text", "")
    return text if isinstance(text, str) else ""


@router.post("/imports/pgn", status_code=201)
async def import_pgn(
    request: Request, authed: Authed, _: Annotated[None, Depends(require_csrf)], db: Db
) -> dict[str, Any]:
    text = (await _read_input(request)).lstrip("﻿")
    try:
        parsed = parse_pgn(text)
    except PgnLimitError as e:
        raise HTTPException(413, str(e)) from None
    errors = [asdict(e) for e in parsed.errors]
    if not parsed.games:
        detail = "No PGN games found" if not errors else "No games could be imported"
        raise HTTPException(400, {"message": detail, "errors": errors})

    user = authed[0]
    hashes = [g.dedupe_hash for g in parsed.games]
    existing = set(
        (
            await db.execute(
                select(Game.dedupe_hash).where(
                    Game.user_id == user.id, Game.dedupe_hash.in_(hashes)
                )
            )
        ).scalars()
    )
    seen = set(existing)
    new: list[Game] = []
    for g in parsed.games:
        if g.dedupe_hash in seen:
            continue
        seen.add(g.dedupe_hash)
        new.append(_new_game(user, g))
    duplicates = len(parsed.games) - len(new)
    db.add_all(new)
    try:
        await db.commit()
    except IntegrityError:  # a concurrent import of the same game won the race
        await db.rollback()
        raise HTTPException(409, "Import conflicted with another import; try again") from None

    parts = [f"{len(new)} imported"]
    if duplicates:
        parts.append(f"{duplicates} already in your library")
    if errors:
        parts.append(f"{len(errors)} failed")
    return {
        "imported": [g.id for g in new],
        "duplicates": duplicates,
        "errors": errors,
        "summary": ", ".join(parts),
    }


@router.get("/games")
async def list_games(authed: Authed, db: Db) -> GameList:
    rows = (
        await db.execute(
            select(Game)
            .where(Game.user_id == authed[0].id)
            .order_by(Game.played_at.desc().nulls_last(), Game.id.desc())
        )
    ).scalars()
    return GameList(items=[GameSummary.model_validate(r, from_attributes=True) for r in rows])


async def _own_game(db: AsyncSession, user: User, game_id: int) -> Game:
    game = await db.get(Game, game_id)
    if game is None or game.user_id != user.id:
        raise HTTPException(404, "Game not found")
    return game


@router.get("/games/{game_id}")
async def get_game(game_id: int, authed: Authed, db: Db) -> GameDetail:
    game = await _own_game(db, authed[0], game_id)
    return GameDetail.model_validate(game, from_attributes=True)
