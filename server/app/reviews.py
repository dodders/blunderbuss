import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import Authed, Db, require_csrf
from .models import Game, Review, ReviewMove
from .queue import TERMINAL, Job, JobQueue

router = APIRouter()
KEY_LABELS = ("blunder", "mistake", "miss")


class StartReview(BaseModel):
    preset: Literal["quick", "standard", "deep"] = "standard"


def _queue(request: Request) -> JobQueue:
    q: JobQueue = request.app.state.queue
    return q


@router.post("/games/{game_id}/reviews", status_code=202)
async def start_review(
    game_id: int,
    body: StartReview,
    request: Request,
    authed: Authed,
    _: None = Depends(require_csrf),
    *,
    db: Db,
) -> dict[str, Any]:
    user = authed[0]
    game = await db.get(Game, game_id)
    if game is None or game.user_id != user.id:
        raise HTTPException(404, "Game not found")
    review = Review(game_id=game.id, preset=body.preset, status="queued")
    db.add(review)
    await db.commit()
    job = Job(
        id=uuid.uuid4().hex,
        review_id=review.id,
        game_id=game.id,
        user_id=user.id,
        preset=body.preset,
    )
    queue = _queue(request)
    await queue.set_state(
        job.id,
        {"status": "queued", "review_id": review.id, "user_id": user.id, "ply": 0, "total": 0},
    )
    await queue.enqueue(job)
    return {"review_id": review.id, "job_id": job.id}


async def review_payload(db: AsyncSession, review: Review) -> dict[str, Any]:
    rows = (
        (
            await db.execute(
                select(ReviewMove).where(ReviewMove.review_id == review.id).order_by(ReviewMove.ply)
            )
        )
        .scalars()
        .all()
    )
    moves = [
        {
            "ply": m.ply,
            "san": m.san,
            "uci": m.uci,
            "fen_before": m.fen_before,
            "eval_before": m.eval_before,
            "eval_after": m.eval_after,
            "best_uci": m.best_uci,
            "best_pv": m.best_pv,
            "threat_pv": m.threat_pv,
            "win_loss": m.win_loss,
            "classification": m.classification,
            "motifs": m.motifs,
            "explanation": m.explanation,
        }
        for m in rows
    ]
    return {
        "id": review.id,
        "game_id": review.game_id,
        "status": review.status,
        "preset": review.preset,
        "engine_version": review.engine_version,
        "accuracy_white": review.accuracy_white,
        "accuracy_black": review.accuracy_black,
        "moves": moves,
        "key_moments": [m["ply"] for m in moves if m["classification"] in KEY_LABELS],
    }


@router.get("/reviews/{review_id}")
async def get_review(review_id: int, authed: Authed, db: Db) -> dict[str, Any]:
    review = await db.get(Review, review_id)
    game = await db.get(Game, review.game_id) if review else None
    if review is None or game is None or game.user_id != authed[0].id:
        raise HTTPException(404, "Review not found")
    return await review_payload(db, review)


def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


async def job_event_stream(
    queue: JobQueue, job_id: str, first: dict[str, Any], heartbeat: float
) -> AsyncIterator[str]:
    events = queue.subscribe(job_id).__aiter__()
    pending = asyncio.ensure_future(events.__anext__())
    await asyncio.sleep(0)  # let the subscription start before reading the snapshot
    try:
        snapshot = await queue.get_state(job_id) or first
        yield _sse(snapshot)
        if snapshot["status"] in TERMINAL:
            return
        while True:
            done, _ = await asyncio.wait({pending}, timeout=heartbeat)
            if not done:
                yield ": heartbeat\n\n"  # keeps Cloudflare from closing an idle stream
                continue
            event = pending.result()
            pending = asyncio.ensure_future(events.__anext__())
            yield _sse(event)
            if event["status"] in TERMINAL:
                return
    finally:
        pending.cancel()
        with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
            await pending
        await events.aclose()  # type: ignore[attr-defined]


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request, authed: Authed) -> StreamingResponse:
    queue = _queue(request)
    first = await queue.get_state(job_id)
    if first is None or first.get("user_id") != authed[0].id:
        raise HTTPException(404, "Job not found")
    heartbeat: float = request.app.state.settings.sse_heartbeat_s

    return StreamingResponse(
        job_event_stream(queue, job_id, first, heartbeat),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def queue_reviews(
    db: AsyncSession, queue: JobQueue, user_id: int, game_ids: list[int], preset: str
) -> list[str]:
    """Create a queued review and job for each game; returns the job ids."""
    job_ids = []
    for game_id in game_ids:
        review = Review(game_id=game_id, preset=preset, status="queued")
        db.add(review)
        await db.commit()
        job = Job(uuid.uuid4().hex, review.id, game_id, user_id, preset)
        await queue.set_state(
            job.id,
            {"status": "queued", "review_id": review.id, "user_id": user_id, "ply": 0, "total": 0},
        )
        await queue.enqueue(job)
        job_ids.append(job.id)
    return job_ids
