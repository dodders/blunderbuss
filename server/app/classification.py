"""Move classification from win-probability loss. Pure: no engine, no database.

All win percentages are from the point of view of the side that moved.
"""

from dataclasses import dataclass
from typing import Literal

Label = Literal[
    "brilliant",
    "great",
    "best",
    "excellent",
    "good",
    "book",
    "inaccuracy",
    "mistake",
    "miss",
    "blunder",
    "forced",
]


@dataclass(frozen=True)
class Thresholds:
    """Upper bounds (inclusive) of each band, in win-probability points. Tunable in settings."""

    excellent: float = 2.0
    good: float = 5.0
    inaccuracy: float = 10.0
    mistake: float = 20.0  # anything above this is a blunder
    winning: float = 70.0  # winning -> losing is always a blunder
    losing: float = 30.0
    great_gap: float = 10.0  # second-best move must lose at least this much
    brilliant_max_before: float = 90.0  # not brilliant when already this winning


@dataclass(frozen=True)
class MoveFacts:
    best_win: float  # win% after the engine's best move (== win% of the position before)
    played_win: float  # win% after the move actually played
    is_best: bool
    second_best_win: float | None  # win% after the engine's second-best move, if any
    legal_moves: int
    is_book: bool
    sacrifices_material: bool  # computed elsewhere from a static exchange check
    opponent_class: str | None  # classification of the opponent's previous move


def _base(loss: float, facts: MoveFacts, t: Thresholds) -> Label:
    if facts.best_win >= t.winning and facts.played_win <= t.losing:
        return "blunder"
    if facts.is_best:
        return "best"
    if loss <= t.excellent:
        return "excellent"
    if loss <= t.good:
        return "good"
    if loss <= t.inaccuracy:
        return "inaccuracy"
    if loss <= t.mistake:
        return "mistake"
    return "blunder"


DEFAULT_THRESHOLDS = Thresholds()


def classify(facts: MoveFacts, t: Thresholds = DEFAULT_THRESHOLDS) -> Label:
    loss = max(0.0, facts.best_win - facts.played_win)
    if facts.legal_moves == 1:
        return "forced"
    base = _base(loss, facts, t)
    # A named line is theory, except for joke "openings" such as the Fool's Mate: a move that
    # throws the game away is still a blunder.
    if facts.is_book and base != "blunder":
        return "book"

    if (
        base in ("best", "excellent")
        and facts.sacrifices_material
        and facts.best_win < t.brilliant_max_before
        and facts.played_win > t.losing
    ):
        return "brilliant"
    if (
        base == "best"
        and facts.second_best_win is not None
        and facts.best_win - facts.second_best_win >= t.great_gap
    ):
        return "great"
    # Miss: the opponent just erred, and this move gives back at least half of the
    # advantage that the best move would have kept (an advantage is win% above 50).
    if (
        base in ("inaccuracy", "mistake")
        and facts.opponent_class in ("mistake", "blunder")
        and facts.best_win > 50
        and loss >= (facts.best_win - 50) / 2
    ):
        return "miss"
    return base
