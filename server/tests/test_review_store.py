from sqlalchemy import select

from app.engine import DbCache
from app.evals import Line, PositionEval
from app.models import Game, Review, ReviewMove, User
from app.review import review_game
from app.review_store import save_review
from app.scoring import Score
from tests.test_review import FOOLS, FOOLS_TABLE, scripted


async def test_db_cache_round_trip_keyed_by_fen_version_depth_multipv(session_factory) -> None:  # type: ignore[no-untyped-def]
    cache = DbCache(session_factory)
    value = PositionEval(
        [Line("e2e4", Score(cp=31), ["e2e4", "e7e5"]), Line("d2d4", Score(mate=-3), ["d2d4"])]
    )
    assert await cache.get("fen", "sf16", 18, 3) is None
    await cache.put("fen", "sf16", 18, 3, value)
    assert await cache.get("fen", "sf16", 18, 3) == value
    assert await cache.get("fen", "sf17", 18, 3) is None  # new engine version: cache miss
    assert await cache.get("fen", "sf16", 22, 3) is None
    assert await cache.get("fen", "sf16", 18, 1) is None
    await cache.put("fen", "sf16", 18, 3, PositionEval([Line("a2a3", Score(cp=0), ["a2a3"])]))
    again = await cache.get("fen", "sf16", 18, 3)
    assert again is not None and again.lines[0].move == "a2a3"  # overwritten, not duplicated


async def test_save_review_persists_summary_and_every_move(session_factory) -> None:  # type: ignore[no-untyped-def]
    result = await review_game(FOOLS, scripted(FOOLS_TABLE))
    async with session_factory() as db:
        user = User(email="a@example.com", password_hash="x")
        db.add(user)
        await db.flush()
        game = Game(
            user_id=user.id,
            source="pgn",
            pgn=FOOLS,
            white="a",
            black="b",
            result="0-1",
            dedupe_hash="h",
            tags=[],
            note="",
        )
        db.add(game)
        await db.flush()
        review = await save_review(db, game.id, "standard", "Stockfish 16", result)
        assert review.status == "done" and review.engine_version == "Stockfish 16"

    async with session_factory() as db:
        saved = (await db.execute(select(Review))).scalar_one()
        assert saved.accuracy_white == result.accuracy_white
        rows = (await db.execute(select(ReviewMove).order_by(ReviewMove.ply))).scalars().all()
        assert [r.san for r in rows] == ["f3", "e5", "g4", "Qh4#"]
        g4 = rows[2]
        assert g4.classification == "blunder"
        assert g4.eval_after == {"mate": -1} and g4.eval_before == {"cp": 40}
        assert g4.threat_pv == ["d8h4"] and "Qh4#" in g4.explanation
        assert g4.facts["punish_san"] == "Qh4#"
