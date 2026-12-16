from app.explain import ExplainFacts, explain
from app.motifs import Motif


def facts(**kw: object) -> ExplainFacts:
    base: dict[str, object] = dict(san="Bc4", label="mistake", ply=7)
    base.update(kw)
    return ExplainFacts(**base)  # type: ignore[arg-type]


def test_headline_per_label() -> None:
    assert explain(facts(label="blunder", san="Nxe5")).startswith("Nxe5 is a blunder.")
    assert explain(facts(label="best")) == "Bc4 is the best move."
    assert explain(facts(label="forced")) == "Bc4 is forced: it is the only legal move."
    assert explain(facts(label="book")) == "Bc4 is a book move."
    assert explain(facts(label="miss")).startswith("Bc4 is a miss.")
    assert explain(facts(label="inaccuracy")).startswith("Bc4 is an inaccuracy.")


def test_nothing_is_claimed_without_facts() -> None:
    assert explain(facts(label="mistake")) == "Bc4 is a mistake."


def test_allowed_pin_and_better_move_with_edge() -> None:
    text = explain(
        facts(
            punish_san="Qa4",
            allowed=[Motif("pin", 0, ("a4", "f6", "d1"), None)],
            best_san="Nd5",
            best_edge=1.2,
        )
    )
    assert text == (
        "Bc4 is a mistake. It allows Qa4, which pins the piece on f6. "
        "Best was Nd5, keeping a 1.2-pawn edge."
    )


def test_missed_tactics() -> None:
    fork = Motif("fork", 0, ("c7", "a8", "e8"), None)
    assert "Missed fork" in explain(facts(best_san="Nc7+", missed=[fork], ply=0))
    assert "Missed mate in 3" in explain(
        facts(best_san="Qh7+", missed=[Motif("mate", 4, ("h7",), 3)], ply=0)
    )
    hang = Motif("hanging_piece", 0, ("d5",), None)
    assert "undefended piece on d5" in explain(facts(best_san="Qxd5", missed=[hang]))


def test_allowed_mate() -> None:
    text = explain(
        facts(label="blunder", punish_san="Qxf7#", allowed=[Motif("mate", 0, ("f7",), 1)])
    )
    assert "It allows Qxf7#, which is mate in 1." in text


def test_edge_phrases() -> None:
    assert "equalising" in explain(facts(best_san="Nd5", best_edge=0.1))
    assert "keeping a 2.0-pawn edge" in explain(facts(best_san="Nd5", best_edge=2.04))
    assert "limiting the damage to a 1.5-pawn deficit" in explain(
        facts(best_san="Nd5", best_edge=-1.5)
    )
    assert "mate in 2" in explain(facts(best_san="Qh5", best_mate=2))


def test_material_facts() -> None:
    assert "loses a knight" in explain(facts(piece_lost="knight"))


def test_templates_vary_but_deterministically() -> None:
    fork = Motif("fork", 0, ("c7", "a8", "e8"), None)
    texts = {explain(facts(best_san="Nc7+", missed=[fork], ply=p)) for p in range(6)}
    assert len(texts) > 1
    assert explain(facts(best_san="Nc7+", missed=[fork], ply=3)) == explain(
        facts(best_san="Nc7+", missed=[fork], ply=3)
    )
    assert all("fork" in t.lower() for t in texts)


def test_the_most_important_motif_is_reported_first() -> None:
    pin = Motif("pin", 0, ("h4", "h2", "h1"), None)
    mate = Motif("mate", 0, ("h4",), 1)
    text = explain(facts(label="blunder", punish_san="Qh4#", allowed=[pin, mate]))
    assert "mate in 1" in text and "pins" not in text
    fork = Motif("fork", 0, ("c7", "a8", "e8"), None)
    text = explain(facts(best_san="Nc7+", missed=[pin, fork], ply=0))
    assert "fork" in text.lower() and "pin" not in text.lower()


def test_phase_4_motifs_are_allowed_and_missed_in_words() -> None:
    cases = {
        "double_check": (("e1", "c7"), "double check"),
        "discovered_attack": (("e1", "e7"), "discovered attack"),
        "back_rank_mate": (("a8",), "back-rank mate"),
        "removal_of_defender": (("f7", "d8"), "defender"),
        "promotion": (("a8",), "promot"),
    }
    for kind, (squares, word) in cases.items():
        m = Motif(kind, 0, squares, None)
        assert word in explain(facts(punish_san="Rxf7", allowed=[m])), kind
        assert word in explain(facts(missed=[m])).lower(), kind


def test_back_rank_mate_outranks_plain_mate_in_missed_text() -> None:
    mate = Motif("mate", 0, ("a8",), 1)
    back = Motif("back_rank_mate", 0, ("a8",), None)
    assert "back-rank" in explain(facts(missed=[mate, back]))
