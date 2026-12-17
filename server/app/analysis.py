"""Analyse one game. The browser posts the PGN of the game the user picked (pasted, uploaded or
chosen from a Lichess / Chess.com list); the review streams back over SSE and nothing is stored.

Events are `data: {...}` lines: `running` with `ply` / `total`, then `done` with the `review`, or
`failed` with an `error`. The engine host runs one game at a time, so a second request waits.
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .auth import Authed, require_csrf
from .engine import EngineHost
from .evals import score_to_json
from .openings import is_book
from .pgn import MAX_BYTES, PgnLimitError, parse_pgn
from .review import ReviewResult, review_game

router = APIRouter()
KEY_LABELS = ("blunder", "mistake", "miss")


class AnalysisIn(BaseModel):
    pgn: str = Field(max_length=MAX_BYTES)
    preset: Literal["quick", "standard", "deep"] | None = None  # None: the server default


def review_payload(result: ReviewResult, preset: str, engine_version: str) -> dict[str, Any]:
    moves = [
        {
            "ply": m.ply,
            "san": m.san,
            "uci": m.uci,
            "fen_before": m.fen_before,
            "eval_before": score_to_json(m.eval_before),
            "eval_after": score_to_json(m.eval_after),
            "best_uci": m.best_uci,
            "best_pv": m.best_pv,
            "threat_pv": m.threat_pv,
            "win_loss": m.win_loss,
            "classification": m.classification,
            "motifs": m.motifs,
            "explanation": m.explanation,
        }
        for m in result.moves
    ]
    return {
        "preset": preset,
        "engine_version": engine_version,
        "accuracy_white": result.accuracy_white,
        "accuracy_black": result.accuracy_black,
        "moves": moves,
        "key_moments": [m["ply"] for m in moves if m["classification"] in KEY_LABELS],
    }


def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


async def analysis_stream(host: EngineHost, pgn: str, preset: str) -> AsyncIterator[str]:
    events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def progress(done: int, total: int) -> None:
        await events.put({"status": "running", "ply": done, "total": total})

    async def run() -> None:
        try:
            async with host.session(preset) as (analyse, version):
                result = await review_game(pgn, analyse, is_book=is_book, on_progress=progress)
            await events.put({"status": "done", "review": review_payload(result, preset, version)})
        except Exception as e:
            await events.put({"status": "failed", "error": str(e) or type(e).__name__})
        finally:
            await events.put(None)

    task = asyncio.ensure_future(run())
    try:
        yield _sse({"status": "queued" if host.busy else "running", "ply": 0, "total": 0})
        while (event := await events.get()) is not None:
            yield _sse(event)
    finally:  # the client went away: stop the engine work
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


@router.post("/analysis")
async def analyse_game(
    body: AnalysisIn,
    request: Request,
    authed: Authed,
    _: Annotated[None, Depends(require_csrf)],
) -> StreamingResponse:
    try:
        parsed = parse_pgn(body.pgn)
    except PgnLimitError as e:
        raise HTTPException(413, str(e)) from None
    if len(parsed.games) != 1:
        raise HTTPException(422, "Send exactly one game to analyse")
    host: EngineHost = request.app.state.engine_host
    return StreamingResponse(
        analysis_stream(
            host, parsed.games[0].pgn, body.preset or request.app.state.settings.default_preset
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
