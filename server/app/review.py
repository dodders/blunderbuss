"""Review pipeline: PGN + an analyser -> per-move results. No engine or database here.

The analyser is any async `fen -> PositionEval`, so tests script it and the worker plugs in
Stockfish plus the position cache.
"""

import io
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import chess
import chess.pgn

from .classification import DEFAULT_THRESHOLDS, MoveFacts, Thresholds, classify
from .evals import Analyser, PositionEval
from .explain import ExplainFacts, explain
from .motifs import Motif, tag_line
from .scoring import (
    Color,
    Score,
    game_accuracy,
    move_accuracy,
    volatility_weights,
    win_pct,
)

PV_PLIES = 10
_MATERIAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
_BAD = ("inaccuracy", "mistake", "miss", "blunder")
_KEY = ("blunder", "mistake", "miss")
Progress = Callable[[int, int], Awaitable[None]]


@dataclass
class ReviewMove:
    ply: int  # 1-based
    san: str
    uci: str
    fen_before: str
    eval_before: Score  # White's point of view
    eval_after: Score
    best_uci: str | None
    best_pv: list[str]
    threat_pv: list[str]
    win_loss: float
    accuracy: float
    classification: str
    motifs: list[dict[str, Any]]
    explanation: str
    facts: dict[str, Any]


@dataclass
class ReviewResult:
    moves: list[ReviewMove] = field(default_factory=list)
    accuracy_white: float | None = None
    accuracy_black: float | None = None
    key_moments: list[int] = field(default_factory=list)  # plies of blunders, mistakes, misses


def terminal_eval(board: chess.Board) -> PositionEval:
    """Result of a finished game, decided without the engine."""
    if board.is_checkmate():
        return PositionEval([], Score(cp=-32000 if board.turn == chess.WHITE else 32000))
    return PositionEval([], Score(cp=0))


def top_score(e: PositionEval) -> Score:
    if e.lines:
        return e.lines[0].score
    assert e.terminal_score is not None
    return e.terminal_score


def _material_diff(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for piece in board.piece_map().values():
        v = _MATERIAL.get(piece.piece_type, 0)
        total += v if piece.color == color else -v
    return total


def sacrifices_material(board: chess.Board, move: chess.Move, reply_pv: list[str]) -> bool:
    """True if, after the move and the next 4 plies of the engine's line, the mover is still
    down at least two points of material compared with before the move."""
    mover = board.turn
    before = _material_diff(board, mover)
    b = board.copy()
    b.push(move)
    for uci in reply_pv[:4]:
        m = chess.Move.from_uci(uci)
        if m not in b.legal_moves:
            break
        b.push(m)
    return _material_diff(b, mover) <= before - 2


def _tag(fen: str, pv: list[str]) -> list[Motif]:
    try:
        return tag_line(fen, pv[:PV_PLIES])
    except ValueError:
        return []


def _san(board: chess.Board, uci: str | None) -> str | None:
    if not uci:
        return None
    try:
        return board.san(chess.Move.from_uci(uci))
    except ValueError:
        return None


async def review_game(
    pgn: str,
    analyse: Analyser,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    is_book: Callable[[str], bool] | None = None,
    on_progress: Progress | None = None,
) -> ReviewResult:
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None or game.errors:
        raise ValueError("could not read the game")
    played = list(game.mainline_moves())
    if not played:
        raise ValueError("the game has no moves")

    boards = [game.board()]
    for move in played:
        nxt = boards[-1].copy()
        nxt.push(move)
        boards.append(nxt)

    evals: list[PositionEval] = []
    in_book = is_book is not None  # book only holds until the first move that leaves it
    for i, board in enumerate(boards):
        evals.append(terminal_eval(board) if board.is_game_over() else await analyse(board.fen()))
        if on_progress:
            await on_progress(i + 1, len(boards))

    weights = volatility_weights([win_pct(top_score(e), "w") for e in evals])
    result = ReviewResult()
    accs: dict[bool, list[float]] = {chess.WHITE: [], chess.BLACK: []}
    wts: dict[bool, list[float]] = {chess.WHITE: [], chess.BLACK: []}
    previous: str | None = None

    for i, move in enumerate(played):
        booked = bool(in_book and is_book and is_book(boards[i + 1].fen()))
        in_book = booked
        board, before, after = boards[i], evals[i], evals[i + 1]
        mover = board.turn
        color: Color = "w" if mover == chess.WHITE else "b"
        best = before.lines[0]
        best_win = win_pct(best.score, color)
        is_best = move.uci() == best.move
        after_score = top_score(after)
        played_win = best_win if is_best else min(best_win, win_pct(after_score, color))
        loss = max(0.0, best_win - played_win)
        reply_pv = after.lines[0].pv if after.lines else []

        label = classify(
            MoveFacts(
                best_win=best_win,
                played_win=played_win,
                is_best=is_best,
                second_best_win=win_pct(before.lines[1].score, color)
                if len(before.lines) > 1
                else None,
                legal_moves=board.legal_moves.count(),
                is_book=booked,
                sacrifices_material=sacrifices_material(board, move, reply_pv),
                opponent_class=previous,
            ),
            thresholds,
        )
        previous = label

        missed = _tag(board.fen(), best.pv) if label in _BAD else []
        allowed = _tag(boards[i + 1].fen(), reply_pv) if label in _BAD and reply_pv else []
        sign = 1 if mover == chess.WHITE else -1
        best_mate = best_edge = None
        if best.score.mate is not None:
            if (best.score.mate > 0) == (mover == chess.WHITE):
                best_mate = abs(best.score.mate)
        else:
            best_edge = sign * (best.score.cp or 0) / 100
        san = board.san(move)
        facts = ExplainFacts(
            san=san,
            label=label,
            ply=i + 1,
            best_san=None if is_best else _san(board, best.move),
            best_edge=best_edge,
            best_mate=best_mate,
            missed=missed,
            allowed=allowed,
            punish_san=_san(boards[i + 1], reply_pv[0]) if reply_pv else None,
        )
        acc = move_accuracy(loss)
        accs[mover].append(acc)
        wts[mover].append(weights[i])
        result.moves.append(
            ReviewMove(
                ply=i + 1,
                san=san,
                uci=move.uci(),
                fen_before=board.fen(),
                eval_before=best.score,
                eval_after=after_score,
                best_uci=best.move,
                best_pv=best.pv[:PV_PLIES],
                threat_pv=reply_pv[:PV_PLIES],
                win_loss=loss,
                accuracy=acc,
                classification=label,
                motifs=[asdict(m) for m in (*missed, *allowed)],
                explanation=explain(facts),
                facts=asdict(facts),
            )
        )
        if label in _KEY:
            result.key_moments.append(i + 1)

    result.accuracy_white = game_accuracy(accs[chess.WHITE], wts[chess.WHITE])
    result.accuracy_black = game_accuracy(accs[chess.BLACK], wts[chess.BLACK])
    return result
