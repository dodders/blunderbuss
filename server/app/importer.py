"""Shared import storage: de-duplicate parsed games against the user's library and save them."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Game, User
from .pgn import ParsedGame


class ImportConflict(Exception):
    """A concurrent import saved the same game first."""


@dataclass
class StoreResult:
    new: list[Game]
    duplicates: int


def summary(imported: int, duplicates: int, failed: int) -> str:
    parts = [f"{imported} imported"]
    if duplicates:
        parts.append(f"{duplicates} already in your library")
    if failed:
        parts.append(f"{failed} failed")
    return ", ".join(parts)


async def store_games(
    db: AsyncSession,
    user: User,
    parsed: list[ParsedGame],
    source: str,
    source_ids: list[str | None] | None = None,
) -> StoreResult:
    """Identity is source + source game id; PGN uploads (and any source) also match on the
    hash of start position, moves, players and date."""
    ids = source_ids or [None] * len(parsed)
    hashes = [g.dedupe_hash for g in parsed]
    seen_hashes = set(
        (
            await db.execute(
                select(Game.dedupe_hash).where(
                    Game.user_id == user.id, Game.dedupe_hash.in_(hashes)
                )
            )
        ).scalars()
    )
    wanted = [i for i in ids if i]
    seen_ids: set[str | None] = set()
    if wanted:
        seen_ids = set(
            (
                await db.execute(
                    select(Game.source_game_id).where(
                        Game.user_id == user.id,
                        Game.source == source,
                        Game.source_game_id.in_(wanted),
                    )
                )
            ).scalars()
        )
    new: list[Game] = []
    for g, sid in zip(parsed, ids, strict=True):
        if g.dedupe_hash in seen_hashes or (sid and sid in seen_ids):
            continue
        seen_hashes.add(g.dedupe_hash)
        if sid:
            seen_ids.add(sid)
        new.append(_new_game(user, g, source, sid))
    db.add_all(new)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ImportConflict from None
    return StoreResult(new, len(parsed) - len(new))


def _new_game(user: User, g: ParsedGame, source: str, source_game_id: str | None) -> Game:
    return Game(
        user_id=user.id,
        source=source,
        source_game_id=source_game_id,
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
