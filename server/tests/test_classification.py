import pytest

from app.classification import MoveFacts, Thresholds, classify


def facts(**kw: object) -> MoveFacts:
    base: dict[str, object] = dict(
        best_win=50.0,
        played_win=50.0,
        is_best=False,
        second_best_win=None,
        legal_moves=30,
        is_book=False,
        sacrifices_material=False,
        opponent_class=None,
    )
    base.update(kw)
    return MoveFacts(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("loss", "label"),
    [
        (0.0, "excellent"),  # not the engine move, but no loss
        (2.0, "excellent"),
        (2.01, "good"),
        (5.0, "good"),
        (5.01, "inaccuracy"),
        (10.0, "inaccuracy"),
        (10.01, "mistake"),
        (20.0, "mistake"),
        (20.01, "blunder"),
        (60.0, "blunder"),
    ],
)
def test_base_bands_by_win_probability_loss(loss: float, label: str) -> None:
    assert classify(facts(best_win=55.0, played_win=55.0 - loss)) == label


def test_engine_top_move_is_best() -> None:
    assert classify(facts(is_best=True)) == "best"


def test_turning_a_win_into_a_loss_is_a_blunder_even_if_loss_is_small() -> None:
    assert classify(facts(best_win=71.0, played_win=29.0)) == "blunder"
    # Winning (>=70) to losing (<=30) is always a blunder, whatever the band says
    t = Thresholds(mistake=99.0)
    assert classify(facts(best_win=70.0, played_win=30.0), t) == "blunder"
    assert classify(facts(best_win=69.0, played_win=30.0), t) != "blunder"


def test_thresholds_are_tunable() -> None:
    t = Thresholds(excellent=5.0)
    assert classify(facts(best_win=55.0, played_win=51.0), t) == "excellent"
    assert classify(facts(best_win=55.0, played_win=51.0)) == "good"


def test_forced_when_only_one_legal_move_beats_everything() -> None:
    assert classify(facts(legal_moves=1, is_book=True, is_best=True)) == "forced"


def test_a_book_move_that_loses_the_game_is_still_a_blunder() -> None:
    assert classify(facts(is_book=True, best_win=60, played_win=0)) == "blunder"


def test_book_applies_to_opening_moves() -> None:
    assert classify(facts(is_book=True, best_win=50, played_win=40)) == "book"


def test_great_is_the_only_good_move_in_a_critical_position() -> None:
    assert classify(facts(is_best=True, second_best_win=39.9, best_win=50)) == "great"
    assert classify(facts(is_best=True, second_best_win=40.1, best_win=50)) == "best"
    # a non-best move is never "great"
    assert classify(facts(second_best_win=0.0, best_win=50, played_win=49)) == "excellent"


def test_brilliant_needs_a_sacrifice_and_a_not_yet_decided_position() -> None:
    sac = dict(sacrifices_material=True, is_best=True, best_win=60.0, played_win=60.0)
    assert classify(facts(**sac)) == "brilliant"
    assert (
        classify(facts(**{**sac, "best_win": 90.0, "played_win": 90.0})) == "best"
    )  # already winning
    assert (
        classify(facts(**{**sac, "best_win": 25.0, "played_win": 25.0})) == "best"
    )  # still losing after
    assert (
        classify(facts(**{**sac, "is_best": False, "best_win": 61.0, "played_win": 60.0}))
        == "brilliant"
    )  # excellent
    assert (
        classify(facts(**{**sac, "is_best": False, "best_win": 70.0, "played_win": 62.0}))
        != "brilliant"
    )


def test_brilliant_outranks_great() -> None:
    f = facts(
        sacrifices_material=True, is_best=True, best_win=60.0, played_win=60.0, second_best_win=20.0
    )
    assert classify(f) == "brilliant"


def test_miss_when_a_mistake_is_not_punished() -> None:
    # opponent just blundered; best keeps 80% (30 above even), we only keep 62 -> gave back 18 >= 15
    f = facts(best_win=80.0, played_win=62.0, opponent_class="blunder")
    assert classify(f) == "miss"
    # a small slip does not count as a miss
    assert classify(facts(best_win=80.0, played_win=76.0, opponent_class="blunder")) == "good"
    # no opponent error, no miss
    assert classify(facts(best_win=80.0, played_win=62.0, opponent_class="good")) == "mistake"
    # a full blunder stays a blunder
    assert classify(facts(best_win=80.0, played_win=40.0, opponent_class="mistake")) == "blunder"
