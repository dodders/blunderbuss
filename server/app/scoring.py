"""Win probability and accuracy. Pure functions: no engine, no database.

Formulas follow the PRD (the published Lichess models). Scores are stored from White's
point of view; `win_pct` converts for whichever side is asked about.
"""

import math
import statistics
from dataclasses import dataclass
from typing import Literal

Color = Literal["w", "b"]


@dataclass(frozen=True)
class Score:
    """An engine score from White's point of view: centipawns or mate-in-N (negative: Black mates)."""

    cp: int | None = None
    mate: int | None = None

    def __post_init__(self) -> None:
        if (self.cp is None) == (self.mate is None):
            raise ValueError("exactly one of cp or mate is required")


def win_pct(score: Score, color: Color) -> float:
    """Winning chances (0-100) for `color`."""
    if score.mate is not None:
        white = 100.0 if score.mate > 0 else 0.0
    else:
        assert score.cp is not None
        white = 50 + 50 * (2 / (1 + math.exp(-0.00368208 * score.cp)) - 1)
    return white if color == "w" else 100 - white


def win_loss(before: Score, after: Score, mover: Color) -> float:
    """Percentage points of winning chances the mover gave away (never negative)."""
    return max(0.0, win_pct(before, mover) - win_pct(after, mover))


def move_accuracy(loss: float) -> float:
    """Accuracy (0-100) of one move from its win-probability loss."""
    return min(100.0, max(0.0, 103.1668 * math.exp(-0.04354 * loss) - 3.1669))


def volatility_weights(win_pcts: list[float]) -> list[float]:
    """Per-move weight: the spread of win% in a sliding window, clamped to [0.5, 12].

    Moves played in swingy stretches count for more than moves in a stable position.
    """
    n = len(win_pcts)
    if n == 0:
        return []
    size = max(2, min(8, n // 10))
    weights: list[float] = []
    for i in range(n):
        window = win_pcts[i : i + size]
        sd = statistics.pstdev(window) if len(window) > 1 else 0.0
        weights.append(min(12.0, max(0.5, sd)))
    return weights


def game_accuracy(accuracies: list[float], weights: list[float]) -> float | None:
    """One side's game accuracy: mean of the weighted mean and the harmonic mean.

    The harmonic mean punishes a few terrible moves; the weighted mean follows volatile play.
    """
    if len(accuracies) != len(weights):
        raise ValueError("accuracies and weights must be the same length")
    if not accuracies:
        return None
    weighted = sum(a * w for a, w in zip(accuracies, weights, strict=True)) / sum(weights)
    harmonic = len(accuracies) / sum(1 / max(a, 0.01) for a in accuracies)
    return (weighted + harmonic) / 2
