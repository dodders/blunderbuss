import json
from pathlib import Path

import pytest

from app.reference import (
    GATE,
    MIN_GAMES,
    RefGame,
    agreement,
    load_reference,
    review_labels,
)
from tests.test_review import FOOLS, FOOLS_TABLE, scripted

REFERENCE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "reference"


def test_agreement_counts_only_labelled_plies() -> None:
    refs = [RefGame("a", "", {1: "best", 2: "blunder", 3: "good"})]
    pred = {"a": {1: "best", 2: "mistake", 3: "good", 4: "best"}}  # ply 4 is unlabelled
    a = agreement(refs, pred)
    assert (a.matched, a.total) == (2, 3)
    assert a.pct == pytest.approx(2 / 3)
    assert a.mismatches == [("a", 2, "blunder", "mistake")]
    assert a.confusion[("blunder", "mistake")] == 1


def test_agreement_with_nothing_labelled_is_zero_not_an_error() -> None:
    a = agreement([], {})
    assert a.total == 0 and a.pct == 0.0


def test_load_reference_reads_pgn_and_labels_pairs(tmp_path: Path) -> None:
    (tmp_path / "g1.pgn").write_text("1. e4 e5 *")
    (tmp_path / "g1.labels.json").write_text(json.dumps({"labels": {"1": "book", "2": "book"}}))
    (tmp_path / "orphan.pgn").write_text("1. d4 *")  # no labels: ignored
    games = load_reference(tmp_path)
    assert [g.name for g in games] == ["g1"]
    assert games[0].labels == {1: "book", 2: "book"}
    assert "e4" in games[0].pgn


def test_load_reference_rejects_unknown_labels(tmp_path: Path) -> None:
    (tmp_path / "g.pgn").write_text("1. e4 *")
    (tmp_path / "g.labels.json").write_text(json.dumps({"labels": {"1": "amazing"}}))
    with pytest.raises(ValueError, match="amazing"):
        load_reference(tmp_path)


async def test_review_labels_maps_ply_to_classification() -> None:
    labels = await review_labels(FOOLS, scripted(FOOLS_TABLE))
    assert labels[3] == "blunder" and set(labels) == {1, 2, 3, 4}


@pytest.mark.skipif(
    len(load_reference(REFERENCE_DIR)) < MIN_GAMES,
    reason=f"reference set incomplete: needs {MIN_GAMES} hand-labelled games in fixtures/reference",
)
async def test_phase_2_gate_classification_agreement() -> None:
    from app.engine import MemoryCache, StockfishEngine, cached_analyser

    games = load_reference(REFERENCE_DIR)
    engine = await StockfishEngine.start(threads=1, hash_mb=64)
    try:
        analyse = cached_analyser(engine, MemoryCache(), 18)
        predicted = {g.name: await review_labels(g.pgn, analyse) for g in games}
    finally:
        await engine.close()
    a = agreement(games, predicted)
    assert a.pct >= GATE, f"agreement {a.pct:.0%} is below the {GATE:.0%} gate\n{a.report()}"
