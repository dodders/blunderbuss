"""Share links (public read-only reviews), per-move notes and bulk library actions."""

import io
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

import chess.pgn
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import Authed, Db, require_csrf
from .library import own_game
from .models import Game, MoveNote, Review, ReviewMove, ShareLink
from .queue import Job, JobQueue
from .reviews import review_payload

router = APIRouter()
Csrf = Annotated[None, Depends(require_csrf)]


async def _latest_done(db: AsyncSession, game_id: int) -> Review | None:
    return (
        await db.execute(
            select(Review)
            .where(Review.game_id == game_id, Review.status == "done")
            .order_by(Review.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


@router.post("/games/{game_id}/share", status_code=201)
async def create_share(game_id: int, authed: Authed, _: Csrf, db: Db) -> dict[str, str]:
    game = await own_game(db, authed[0], game_id)
    review = await _latest_done(db, game.id)
    if review is None:
        raise HTTPException(409, "Finish a review before sharing it")
    existing = (
        await db.execute(
            select(ShareLink).where(
                ShareLink.review_id == review.id, ShareLink.revoked_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if existing:
        return {"token": existing.token, "path": f"/shared/{existing.token}"}
    token = secrets.token_urlsafe(32)
    db.add(ShareLink(token=token, review_id=review.id, created_by=authed[0].id))
    await db.commit()
    return {"token": token, "path": f"/shared/{token}"}


@router.delete("/games/{game_id}/share", status_code=204)
async def revoke_share(game_id: int, authed: Authed, _: Csrf, db: Db) -> None:
    game = await own_game(db, authed[0], game_id)
    review_ids = select(Review.id).where(Review.game_id == game.id)
    await db.execute(
        update(ShareLink)
        .where(ShareLink.review_id.in_(review_ids), ShareLink.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


@router.get("/shared/{token}")
async def get_shared(token: str, response: Response, db: Db) -> dict[str, Any]:
    link = await db.get(ShareLink, token)
    review = await db.get(Review, link.review_id) if link and link.revoked_at is None else None
    game = await db.get(Game, review.game_id) if review else None
    if review is None or game is None:
        raise HTTPException(404, "This link is not valid")
    response.headers["Cache-Control"] = "no-store"
    return {
        # Only what a viewer needs: no notes, tags, collection or owner details.
        "game": {
            "white": game.white,
            "black": game.black,
            "white_elo": game.white_elo,
            "black_elo": game.black_elo,
            "result": game.result,
            "time_control": game.time_control,
            "opening": game.opening,
            "eco": game.eco,
            "played_at": game.played_at.isoformat() if game.played_at else None,
            "pgn": game.pgn,
        },
        "review": await review_payload(db, review),
    }


class NoteIn(BaseModel):
    text: str = Field(max_length=2000)


def _ply_count(pgn: str) -> int:
    game = chess.pgn.read_game(io.StringIO(pgn))
    return sum(1 for _ in game.mainline_moves()) if game else 0


@router.get("/games/{game_id}/notes")
async def get_notes(game_id: int, authed: Authed, db: Db) -> dict[str, str]:
    game = await own_game(db, authed[0], game_id)
    rows = (
        await db.execute(
            select(MoveNote)
            .where(MoveNote.game_id == game.id, MoveNote.user_id == authed[0].id)
            .order_by(MoveNote.ply)
        )
    ).scalars()
    return {str(n.ply): n.text for n in rows}


@router.put("/games/{game_id}/notes/{ply}")
async def put_note(
    game_id: int, ply: int, body: NoteIn, authed: Authed, _: Csrf, db: Db
) -> dict[str, str]:
    game = await own_game(db, authed[0], game_id)
    if ply < 1 or ply > _ply_count(game.pgn):
        raise HTTPException(422, "ply is outside the game")
    text = body.text.strip()
    key = (game.id, ply, authed[0].id)
    existing = await db.get(MoveNote, key)
    if not text:
        if existing:
            await db.delete(existing)
    elif existing:
        existing.text = text
    else:
        db.add(MoveNote(game_id=game.id, ply=ply, user_id=authed[0].id, text=text))
    await db.commit()
    return {"text": text}


class Bulk(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    action: Literal["delete", "tag", "untag", "review"]
    tag: str | None = Field(default=None, max_length=32)
    preset: Literal["quick", "standard", "deep"] = "standard"

    @field_validator("tag")
    @classmethod
    def _norm(cls, tag: str | None) -> str | None:
        return tag.strip().lower() or None if tag else None

    @model_validator(mode="after")
    def _needs_tag(self) -> "Bulk":
        if self.action in ("tag", "untag") and not self.tag:
            raise ValueError("tag is required for this action")
        return self


@router.post("/games/bulk")
async def bulk(body: Bulk, request: Request, authed: Authed, _: Csrf, db: Db) -> dict[str, Any]:
    user = authed[0]
    games = list(
        (await db.execute(select(Game).where(Game.user_id == user.id, Game.id.in_(body.ids))))
        .scalars()
        .all()
    )
    out: dict[str, Any] = {"affected": len(games), "skipped": len(set(body.ids)) - len(games)}
    if body.action in ("tag", "untag"):
        assert body.tag
        for g in games:
            tags = [t for t in g.tags if t != body.tag]
            g.tags = [*tags, body.tag] if body.action == "tag" else tags
        await db.commit()
    elif body.action == "delete":
        ids = [g.id for g in games]
        reviews = select(Review.id).where(Review.game_id.in_(ids))
        await db.execute(delete(ShareLink).where(ShareLink.review_id.in_(reviews)))
        await db.execute(delete(ReviewMove).where(ReviewMove.review_id.in_(reviews)))
        await db.execute(delete(Review).where(Review.game_id.in_(ids)))
        await db.execute(delete(MoveNote).where(MoveNote.game_id.in_(ids)))
        for g in games:
            await db.delete(g)
        await db.commit()
    else:
        queue: JobQueue = request.app.state.queue
        job_ids = []
        for g in games:
            review = Review(game_id=g.id, preset=body.preset, status="queued")
            db.add(review)
            await db.commit()
            job = Job(uuid.uuid4().hex, review.id, g.id, user.id, body.preset)
            await queue.set_state(
                job.id,
                {
                    "status": "queued",
                    "review_id": review.id,
                    "user_id": user.id,
                    "ply": 0,
                    "total": 0,
                },
            )
            await queue.enqueue(job)
            job_ids.append(job.id)
        out["job_ids"] = job_ids
    return out
