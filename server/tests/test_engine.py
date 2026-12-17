"""Real Stockfish: 1 thread, fixed shallow depth, assert ranges not exact values."""

import chess
import pytest

from app.engine import MemoryCache, StockfishEngine, cached_analyser, find_stockfish
from app.review import review_game

pytestmark = pytest.mark.skipif(find_stockfish() is None, reason="stockfish not installed")

DEPTH = 10


@pytest.fixture
async def engine():  # type: ignore[no-untyped-def]
    e = await StockfishEngine.start(threads=1, hash_mb=16)
    yield e
    await e.close()


async def test_reports_a_version_and_three_ranked_legal_lines(engine) -> None:  # type: ignore[no-untyped-def]
    assert "stockfish" in engine.version.lower()
    result = await engine.analyse(chess.STARTING_FEN, DEPTH, multipv=3)
    assert len(result.lines) == 3
    board = chess.Board()
    for line in result.lines:
        assert chess.Move.from_uci(line.move) in board.legal_moves
        assert line.pv[0] == line.move
        assert line.score.cp is not None and -150 < line.score.cp < 150
    cps = [ln.score.cp for ln in result.lines]
    assert cps == sorted(cps, reverse=True)  # best first (white to move)


async def test_scores_are_from_whites_point_of_view(engine) -> None:  # type: ignore[no-untyped-def]
    # Black to move and a queen up: the score must still be negative (bad for White)
    result = await engine.analyse("4k3/8/8/8/8/8/q7/4K3 b - - 0 1", DEPTH, multipv=1)
    assert result.lines[0].score.cp is not None and result.lines[0].score.cp < -500


async def test_finds_mate_in_one(engine) -> None:  # type: ignore[no-untyped-def]
    result = await engine.analyse("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", DEPTH, multipv=1)
    assert result.lines[0].move == "a1a8"
    assert result.lines[0].score.mate == 1


async def test_cache_makes_the_second_pass_free(engine) -> None:  # type: ignore[no-untyped-def]
    misses: list[int] = []
    analyse = cached_analyser(engine, MemoryCache(), DEPTH, on_miss=lambda: misses.append(1))
    pgn = "1. e4 e5 2. Nf3 Nc6 *"
    await review_game(pgn, analyse)
    first = len(misses)
    assert first == 5
    await review_game(pgn, analyse)
    assert len(misses) == first


async def test_fools_mate_review_end_to_end(engine) -> None:  # type: ignore[no-untyped-def]
    analyse = cached_analyser(engine, MemoryCache(), DEPTH)
    r = await review_game("1. f3 e5 2. g4 Qh4# 0-1", analyse)
    assert r.moves[2].san == "g4" and r.moves[2].classification == "blunder"
    assert "Qh4#" in r.moves[2].explanation
    assert r.accuracy_white is not None and r.accuracy_black is not None
    assert r.accuracy_white < r.accuracy_black
    assert 3 in r.key_moments
