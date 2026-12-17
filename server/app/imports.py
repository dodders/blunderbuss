"""Fetch games to pick from. Nothing is stored: each endpoint parses what it got and returns the
games (with their PGN) so the browser can send the chosen one to `POST /analysis`.

Lichess and Chess.com calls run in the API process (the only service with internet access).
"""

import asyncio
import re
from collections import defaultdict
from dataclasses import asdict
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from .auth import Authed, require_csrf
from .chesscom import ChessComClient
from .lichess import LichessClient
from .pgn import MAX_BYTES, ParsedGame, ParseError, PgnLimitError, parse_pgn
from .provider import ProviderError

router = APIRouter()
RECENT_GAMES = 20
_USERNAME = re.compile(r"^[A-Za-z0-9_-]{2,30}$")
Csrf = Annotated[None, Depends(require_csrf)]


def default_chesscom_factory(
    contact: str | None, cache: dict[str, tuple[str, str]]
) -> ChessComClient:
    return ChessComClient(httpx.AsyncClient(timeout=30), contact=contact, cache=cache)


def default_lichess_factory() -> LichessClient:
    return LichessClient(httpx.AsyncClient(timeout=30))


class UsernameIn(BaseModel):
    username: str


def _game_json(g: ParsedGame, source_game_id: str | None) -> dict[str, Any]:
    return {
        "source_game_id": source_game_id,
        "white": g.white,
        "black": g.black,
        "white_elo": g.white_elo,
        "black_elo": g.black_elo,
        "result": g.result,
        "time_control": g.time_control,
        "opening": g.opening,
        "played_at": g.played_at.isoformat() if g.played_at else None,
        "ply_count": g.ply_count,
        "pgn": g.pgn,
    }


def games_response(fetched: list[tuple[str | None, str]]) -> dict[str, Any]:
    """Parse (source id, PGN text) pairs into the list the picker shows."""
    games: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for number, (source_id, text) in enumerate(fetched, start=1):
        try:
            result = parse_pgn(text)
        except PgnLimitError as e:
            raise HTTPException(413, str(e)) from None
        games += [_game_json(g, source_id) for g in result.games]
        errors += [_error_json(e, source_id) for e in result.errors]
        if not result.games and not result.errors:
            errors.append({"game_number": number, "source_game_id": source_id})
    return {"games": games, "errors": errors}


def _error_json(e: ParseError, source_id: str | None) -> dict[str, Any]:
    return {**asdict(e), "source_game_id": source_id}


def _username(body: UsernameIn, site: str) -> str:
    name = body.username.strip()
    if not _USERNAME.match(name):
        raise HTTPException(422, f"Invalid {site} username")
    return name


async def _fetch(request: Request, user_id: int, fetch: Any) -> list[tuple[str | None, str]]:
    locks: defaultdict[int, asyncio.Lock] = request.app.state.import_locks
    try:
        async with locks[user_id]:  # one provider request at a time per user
            found: list[tuple[str | None, str]] = await fetch()
            return found
    except ProviderError as e:
        raise HTTPException(502, str(e)) from None


@router.post("/imports/lichess")
async def recent_lichess(
    body: UsernameIn, request: Request, authed: Authed, _: Csrf
) -> dict[str, Any]:
    username = _username(body, "Lichess")
    client: LichessClient = request.app.state.lichess_factory()

    async def fetch() -> list[tuple[str | None, str]]:
        found = await client.fetch_user_games(username, max_games=RECENT_GAMES)
        return [(g.id, g.pgn) for g in found]

    return games_response(await _fetch(request, authed[0].id, fetch))


@router.post("/imports/chesscom")
async def recent_chesscom(
    body: UsernameIn, request: Request, authed: Authed, _: Csrf
) -> dict[str, Any]:
    username = _username(body, "Chess.com")
    client: ChessComClient = request.app.state.chesscom_factory()

    async def fetch() -> list[tuple[str | None, str]]:
        found = await client.fetch_recent(username, RECENT_GAMES)
        return [(g.id, g.pgn) for g in found]

    return games_response(await _fetch(request, authed[0].id, fetch))


async def _read_pgn_input(request: Request) -> str:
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


@router.post("/imports/pgn")
async def parse_pasted_pgn(request: Request, authed: Authed, _: Csrf) -> dict[str, Any]:
    text = (await _read_pgn_input(request)).lstrip("﻿")
    result = games_response([(None, text)])
    if not result["games"]:
        message = "No PGN games found" if not result["errors"] else "No games could be read"
        raise HTTPException(400, {"message": message, "errors": result["errors"]})
    return result
