import math

import pytest

from app.scoring import (
    Score,
    game_accuracy,
    move_accuracy,
    volatility_weights,
    win_loss,
    win_pct,
)


def test_even_position_is_fifty_percent() -> None:
    assert win_pct(Score(cp=0), "w") == pytest.approx(50)
    assert win_pct(Score(cp=0), "b") == pytest.approx(50)


def test_lichess_model_reference_values() -> None:
    # W(100) = 50 + 50 * (2 / (1 + e^-0.368208) - 1)
    assert win_pct(Score(cp=100), "w") == pytest.approx(59.1, abs=0.1)
    assert win_pct(Score(cp=300), "w") == pytest.approx(75.1, abs=0.1)
    assert win_pct(Score(cp=1000), "w") == pytest.approx(97.5, abs=0.1)


def test_scores_are_white_pov_and_flip_for_black() -> None:
    s = Score(cp=250)
    assert win_pct(s, "w") + win_pct(s, "b") == pytest.approx(100)
    assert win_pct(s, "b") < 50


def test_monotonic_and_bounded() -> None:
    values = [win_pct(Score(cp=cp), "w") for cp in range(-3000, 3001, 100)]
    assert values == sorted(values)
    assert 0 < min(values) and max(values) < 100


def test_mate_maps_to_extremes() -> None:
    assert win_pct(Score(mate=3), "w") == 100
    assert win_pct(Score(mate=-3), "w") == 0
    assert win_pct(Score(mate=3), "b") == 0
    assert win_pct(Score(mate=-1), "b") == 100


def test_score_needs_exactly_one_of_cp_or_mate() -> None:
    with pytest.raises(ValueError):
        Score()
    with pytest.raises(ValueError):
        Score(cp=1, mate=1)


def test_win_loss_is_from_the_movers_side_and_never_negative() -> None:
    # White moves and drops from +100 to -100 (white POV)
    assert win_loss(Score(cp=100), Score(cp=-100), "w") == pytest.approx(
        win_pct(Score(cp=100), "w") - win_pct(Score(cp=-100), "w")
    )
    # Black moves; white's eval rising is bad for black
    assert win_loss(Score(cp=0), Score(cp=300), "b") == pytest.approx(25.1, abs=0.1)
    # An improvement is not a negative loss
    assert win_loss(Score(cp=0), Score(cp=300), "w") == 0


def test_move_accuracy_formula() -> None:
    assert move_accuracy(0) == pytest.approx(100, abs=0.01)
    assert move_accuracy(20) == pytest.approx(103.1668 * math.exp(-0.04354 * 20) - 3.1669)
    assert move_accuracy(20) == pytest.approx(40.0, abs=0.1)
    assert move_accuracy(100) == 0  # clamped, never negative
    values = [move_accuracy(d) for d in range(0, 60, 5)]
    assert values == sorted(values, reverse=True)


def test_volatility_weights_are_clamped_and_favour_swingy_stretches() -> None:
    calm = [50.0] * 20
    assert all(w == 0.5 for w in volatility_weights(calm))
    swingy = [50, 50, 50, 50, 5, 95, 5, 95, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50]
    w = volatility_weights([float(x) for x in swingy])
    assert len(w) == len(swingy)
    assert max(w) > 5 and all(0.5 <= x <= 12 for x in w)


def test_game_accuracy_is_between_the_mean_and_dominated_by_volatile_moves() -> None:
    accs = [100.0, 100.0, 100.0, 20.0]
    even = game_accuracy(accs, [1.0, 1.0, 1.0, 1.0])
    heavy_blunder = game_accuracy(accs, [1.0, 1.0, 1.0, 10.0])
    assert 20 < heavy_blunder < even < 100


def test_game_accuracy_edge_cases() -> None:
    assert game_accuracy([], []) is None
    assert game_accuracy([88.0], [3.0]) == pytest.approx(88.0)
    with pytest.raises(ValueError):
        game_accuracy([1.0], [1.0, 2.0])
