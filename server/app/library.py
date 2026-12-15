"""The user's game library: list with filters, detail, tags / notes / collection, delete."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Select, Text, cast, delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import Authed, Db, require_csrf
from .models import Game, MoveNote, Review, ReviewMove, ShareLink, User

router = APIRouter()
MAX_TAGS = 20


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
    collection: str | None
    review_id: int | None = None  # latest review of any status
    review_status: str | None = None
    accuracy_white: float | None = None  # from the latest finished review
    accuracy_black: float | None = None
    blunders: int | None = None


class GameDetail(GameSummary):
    pgn: str
    note: str


class GameList(BaseModel):
    items: list[GameSummary]
    total: int
    page: int
    page_size: int


def _latest_done_review_id() -> Any:
    r2 = Review.__table__.alias("r2")
    return (
        select(func.max(r2.c.id))
        .where(r2.c.game_id == Game.id, r2.c.status == "done")
        .correlate(Game)
        .scalar_subquery()
    )


def _contains(column: Any, text: str) -> Any:
    return func.lower(column).contains(text.lower(), autoescape=True)


class Filters(BaseModel):
    source: str | None = None
    result: str | None = None
    time_control: str | None = None
    eco: str | None = None
    opening: str | None = None
    opponent: str | None = None
    player: str | None = None
    color: Literal["white", "black"] | None = None
    q: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    tag: str | None = None
    collection: str | None = None
    has_blunders: bool | None = None
    reviewed: bool | None = None


def apply_filters(stmt: Select[Any], f: Filters) -> Select[Any]:
    if f.source:
        stmt = stmt.where(Game.source == f.source)
    if f.result:
        stmt = stmt.where(Game.result == f.result)
    if f.time_control:
        stmt = stmt.where(Game.time_control == f.time_control)
    if f.eco:
        stmt = stmt.where(func.upper(Game.eco).startswith(f.eco.upper(), autoescape=True))
    if f.opening:
        stmt = stmt.where(_contains(Game.opening, f.opening))
    if f.collection:
        stmt = stmt.where(Game.collection == f.collection)
    if f.date_from:
        stmt = stmt.where(Game.played_at >= f.date_from)
    if f.date_to:
        stmt = stmt.where(Game.played_at <= f.date_to)
    if f.player and f.color:
        mine, theirs = (Game.white, Game.black) if f.color == "white" else (Game.black, Game.white)
        stmt = stmt.where(func.lower(mine) == f.player.lower())
        if f.opponent:
            stmt = stmt.where(_contains(theirs, f.opponent))
    elif f.player:
        stmt = stmt.where(
            (func.lower(Game.white) == f.player.lower())
            | (func.lower(Game.black) == f.player.lower())
        )
        if f.opponent:
            stmt = stmt.where(
                ((func.lower(Game.white) == f.player.lower()) & _contains(Game.black, f.opponent))
                | ((func.lower(Game.black) == f.player.lower()) & _contains(Game.white, f.opponent))
            )
    elif f.opponent:
        stmt = stmt.where(_contains(Game.white, f.opponent) | _contains(Game.black, f.opponent))
    if f.q:
        stmt = stmt.where(
            _contains(Game.white, f.q) | _contains(Game.black, f.q) | _contains(Game.opening, f.q)
        )
    if f.tag:
        # tags are a small JSON list: match on the serialised text (tags are normalised)
        stmt = stmt.where(
            func.lower(cast(Game.tags, Text)).contains(f'"{f.tag.lower()}"', autoescape=True)
        )
    latest = _latest_done_review_id()
    blunder = exists().where(ReviewMove.review_id == latest, ReviewMove.classification == "blunder")
    if f.has_blunders is True:
        stmt = stmt.where(blunder)
    elif f.has_blunders is False:
        stmt = stmt.where(~blunder)
    if f.reviewed is not None:
        stmt = stmt.where((latest.is_not(None)) if f.reviewed else (latest.is_(None)))
    return stmt


@router.get("/games")
async def list_games(
    authed: Authed,
    db: Db,
    filters: Annotated[Filters, Query()],
    sort: Literal["-date", "date", "-created", "created"] = "-date",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> GameList:
    if filters.color and not filters.player:
        raise HTTPException(422, "color needs player (the name you played under)")
    base = apply_filters(select(Game).where(Game.user_id == authed[0].id), filters)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    order = {
        "-date": (Game.played_at.desc().nulls_last(), Game.id.desc()),
        "date": (Game.played_at.asc().nulls_last(), Game.id.asc()),
        "-created": (Game.id.desc(),),
        "created": (Game.id.asc(),),
    }[sort]
    rows = (
        (await db.execute(base.order_by(*order).limit(page_size).offset((page - 1) * page_size)))
        .scalars()
        .all()
    )
    items = await _summaries(db, list(rows))
    return GameList(items=items, total=total, page=page, page_size=page_size)


async def _summaries(db: AsyncSession, games: list[Game]) -> list[GameSummary]:
    ids = [g.id for g in games]
    latest: dict[int, Review] = {}
    done: dict[int, Review] = {}
    if ids:
        for r in (
            await db.execute(select(Review).where(Review.game_id.in_(ids)).order_by(Review.id))
        ).scalars():
            latest[r.game_id] = r
            if r.status == "done":
                done[r.game_id] = r
    blunders: dict[int, int] = {}
    if done:
        counts = await db.execute(
            select(ReviewMove.review_id, func.count())
            .where(
                ReviewMove.review_id.in_([r.id for r in done.values()]),
                ReviewMove.classification == "blunder",
            )
            .group_by(ReviewMove.review_id)
        )
        by_review = dict(counts.all())
        blunders = {gid: by_review.get(r.id, 0) for gid, r in done.items()}
    out = []
    for g in games:
        s = GameSummary.model_validate(g, from_attributes=True)
        if g.id in latest:
            s.review_id, s.review_status = latest[g.id].id, latest[g.id].status
        if g.id in done:
            s.accuracy_white = done[g.id].accuracy_white
            s.accuracy_black = done[g.id].accuracy_black
            s.blunders = blunders[g.id]
        out.append(s)
    return out


async def own_game(db: AsyncSession, user: User, game_id: int) -> Game:
    game = await db.get(Game, game_id)
    if game is None or game.user_id != user.id:
        raise HTTPException(404, "Game not found")
    return game


@router.get("/games/{game_id}")
async def get_game(game_id: int, authed: Authed, db: Db) -> GameDetail:
    game = await own_game(db, authed[0], game_id)
    (summary,) = await _summaries(db, [game])
    return GameDetail(**summary.model_dump(), pgn=game.pgn, note=game.note)


class GamePatch(BaseModel):
    tags: list[str] | None = Field(default=None, max_length=MAX_TAGS)
    note: str | None = Field(default=None, max_length=5000)
    collection: str | None = Field(default=None, max_length=64)

    @field_validator("tags")
    @classmethod
    def _normalise(cls, tags: list[str] | None) -> list[str] | None:
        if tags is None:
            return None
        out: list[str] = []
        for t in tags:
            t = t.strip().lower()
            if len(t) > 32:
                raise ValueError("tags are at most 32 characters")
            if t and t not in out:
                out.append(t)
        return out


@router.patch("/games/{game_id}")
async def patch_game(
    game_id: int,
    body: GamePatch,
    authed: Authed,
    _: Annotated[None, Depends(require_csrf)],
    db: Db,
) -> GameDetail:
    game = await own_game(db, authed[0], game_id)
    sent = body.model_fields_set
    if "tags" in sent and body.tags is not None:
        game.tags = body.tags
    if "note" in sent and body.note is not None:
        game.note = body.note
    if "collection" in sent:
        game.collection = (body.collection or "").strip() or None
    await db.commit()
    return await get_game(game_id, authed, db)


@router.delete("/games/{game_id}", status_code=204)
async def delete_game(
    game_id: int, authed: Authed, _: Annotated[None, Depends(require_csrf)], db: Db
) -> None:
    game = await own_game(db, authed[0], game_id)
    review_ids = select(Review.id).where(Review.game_id == game.id)
    await db.execute(delete(ShareLink).where(ShareLink.review_id.in_(review_ids)))
    await db.execute(delete(ReviewMove).where(ReviewMove.review_id.in_(review_ids)))
    await db.execute(delete(MoveNote).where(MoveNote.game_id == game.id))
    await db.execute(delete(Review).where(Review.game_id == game.id))
    await db.delete(game)
    await db.commit()
