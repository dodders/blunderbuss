"""The review pipeline with a scripted analyser: no engine needed."""

import chess
import pytest

from app.evals import Line, PositionEval
from app.review import ReviewResult, review_game, terminal_eval
from app.scoring import Score

START = chess.STARTING_FEN


def fen_after(*sans: str) -> str:
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return b.fen()


def ev(*lines: tuple[str, Score, list[str] | None]) -> PositionEval:
    return PositionEval([Line(m, s, pv or [m]) for m, s, pv in lines])


def scripted(table: dict[str, PositionEval]):  # type: ignore[no-untyped-def]
    calls: list[str] = []

    async def analyse(fen: str) -> PositionEval:
        calls.append(fen)
        return table[fen]

    analyse.calls = calls  # type: ignore[attr-defined]
    return analyse


# 1. f3 e5 2. g4 Qh4#  (fool's mate): white blunders with g4
FOOLS = "1. f3 e5 2. g4 Qh4# 0-1"
FOOLS_TABLE = {
    START: ev(("e2e4", Score(cp=30), None), ("d2d4", Score(cp=25), None)),
    fen_after("f3"): ev(("e7e5", Score(cp=-20), None)),
    fen_after("f3", "e5"): ev(("e2e4", Score(cp=40), None), ("d2d4", Score(cp=35), None)),
    fen_after("f3", "e5", "g4"): ev(("d8h4", Score(mate=-1), ["d8h4"])),
}


async def run(pgn: str, table: dict[str, PositionEval]) -> ReviewResult:
    return await review_game(pgn, scripted(table))


async def test_fools_mate_classifies_and_explains() -> None:
    r = await run(FOOLS, FOOLS_TABLE)
    assert [m.san for m in r.moves] == ["f3", "e5", "g4", "Qh4#"]
    f3, e5, g4, mate = r.moves
    assert f3.classification in ("mistake", "inaccuracy", "good")  # 30 -> -(-20): drops ~ 7 pts
    assert g4.classification == "blunder"
    assert g4.win_loss > 40
    assert "It allows Qh4#, which is mate in 1." in g4.explanation
    assert g4.best_uci == "e2e4" and g4.threat_pv == ["d8h4"]
    assert any(m["kind"] == "mate" for m in g4.motifs)
    assert mate.classification in ("best", "great", "brilliant", "excellent")
    assert mate.fen_before == fen_after("f3", "e5", "g4")


async def test_scores_are_stored_from_whites_point_of_view() -> None:
    r = await run(FOOLS, FOOLS_TABLE)
    g4 = r.moves[2]
    assert g4.eval_before == Score(cp=40)
    assert g4.eval_after == Score(mate=-1)


async def test_accuracy_reflects_the_blunder() -> None:
    r = await run(FOOLS, FOOLS_TABLE)
    assert r.accuracy_black is not None and r.accuracy_white is not None
    assert r.accuracy_black > 90
    assert r.accuracy_white < r.accuracy_black


async def test_key_moments_list_the_blunders() -> None:
    r = await run(FOOLS, FOOLS_TABLE)
    assert 3 in r.key_moments and 4 not in r.key_moments


async def test_progress_and_one_eval_per_position() -> None:
    seen: list[tuple[int, int]] = []

    async def progress(done: int, total: int) -> None:
        seen.append((done, total))

    analyse = scripted(FOOLS_TABLE)
    await review_game(FOOLS, analyse, on_progress=progress)
    # the final position is checkmate: decided without the engine
    assert len(analyse.calls) == 4  # type: ignore[attr-defined]
    assert seen[-1] == (5, 5) and seen[0] == (1, 5)


async def test_second_best_far_worse_makes_the_best_move_great() -> None:
    table = {
        START: ev(("e2e4", Score(cp=40), None), ("a2a3", Score(cp=-300), None)),
        fen_after("e4"): ev(("e7e5", Score(cp=30), None)),
    }
    r = await run("1. e4 *", table)
    assert r.moves[0].classification == "great"


async def test_forced_label_when_one_legal_move() -> None:
    fen = "k7/8/8/8/8/8/1r6/K7 w - - 0 1"  # white's only legal move is Kxb2
    assert chess.Board(fen).legal_moves.count() == 1
    table = {fen: ev(("a1b2", Score(cp=500), None))}
    r = await run(f'[SetUp "1"]\n[FEN "{fen}"]\n\n1. Kxb2 *', table)
    assert r.moves[0].classification == "forced"


async def test_miss_after_an_opponent_blunder() -> None:
    table = {
        START: ev(("e2e4", Score(cp=30), None)),
        fen_after("g4"): ev(("e7e5", Score(cp=-250), None)),  # black is now much better
        fen_after("g4", "a6"): ev(("d2d4", Score(cp=-20), None)),  # a6 gave most of it back
    }
    g4, a6 = (await run("1. g4 a6 *", table)).moves
    assert g4.classification == "blunder"
    assert a6.classification == "miss"
    assert "miss" in a6.explanation.lower()


def test_terminal_positions_are_decided_without_the_engine() -> None:
    mated_white = chess.Board("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert mated_white.is_checkmate()
    assert terminal_eval(mated_white).lines == []
    assert terminal_eval(mated_white).terminal_score == Score(cp=-32000)
    stalemate = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert stalemate.is_stalemate()
    assert terminal_eval(stalemate).terminal_score == Score(cp=0)


async def test_illegal_or_empty_pgn_is_rejected() -> None:
    with pytest.raises(ValueError):
        await review_game("garbage", scripted({}))
