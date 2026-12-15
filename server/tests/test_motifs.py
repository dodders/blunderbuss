from app.motifs import Motif, tag_line


def kinds(fen: str, pv: list[str]) -> list[str]:
    return [m.kind for m in tag_line(fen, pv)]


def test_knight_fork_of_king_and_rook() -> None:
    fen = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
    (m,) = [m for m in tag_line(fen, ["b5c7"]) if m.kind == "fork"]
    assert m == Motif("fork", 0, ("c7", "a8", "e8"), None)


def test_attacking_two_defended_equal_pieces_is_not_a_fork() -> None:
    # Nc7 attacks two knights, each defended by a pawn: nothing wins
    fen = "4k3/1pp1p3/8/1N6/8/8/8/4K3 w - - 0 1"
    assert "fork" not in kinds(fen, ["b5c7"])


def test_pin_to_the_king() -> None:
    fen = "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1"
    (m,) = [m for m in tag_line(fen, ["f1b5"]) if m.kind == "pin"]
    assert m.squares == ("b5", "c6", "e8")


def test_pin_to_a_more_valuable_piece() -> None:
    # Bb5 pins the c6 knight to the queen on e8
    fen = "4q1k1/8/2n5/8/8/8/8/K4B2 w - - 0 1"
    assert "pin" in kinds(fen, ["f1b5"])


def test_skewer_king_in_front_of_queen() -> None:
    fen = "3q4/8/8/3k4/8/8/8/R3K3 w - - 0 1"
    (m,) = [m for m in tag_line(fen, ["a1d1"]) if m.kind == "skewer"]
    assert m.squares == ("d1", "d5", "d8")
    assert "pin" not in kinds(fen, ["a1d1"])


def test_winning_an_undefended_piece_is_a_hanging_piece() -> None:
    fen = "4k3/8/8/3n4/8/8/8/3QK3 w - - 0 1"
    (m,) = [m for m in tag_line(fen, ["d1d5"]) if m.kind == "hanging_piece"]
    assert m.squares == ("d5",)


def test_taking_a_defended_piece_is_not_hanging() -> None:
    fen = "4k3/8/4p3/3n4/8/8/8/3QK3 w - - 0 1"
    assert "hanging_piece" not in kinds(fen, ["d1d5"])


def test_pawn_grab_is_not_a_hanging_piece() -> None:
    fen = "4k3/8/8/3p4/8/8/8/3QK3 w - - 0 1"
    assert kinds(fen, ["d1d5"]) == []


def test_mate_in_one() -> None:
    fen = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"
    (m,) = tag_line(fen, ["a1a8"])
    assert (m.kind, m.detail, m.ply) == ("mate", 1, 0)


def test_mate_in_two_reports_n_from_the_line_length() -> None:
    fen = "7k/8/8/8/8/8/R7/1R2K3 w - - 0 1"
    ms = [m for m in tag_line(fen, ["a2a7", "h8g8", "b1b8"]) if m.kind == "mate"]
    assert [(m.detail, m.ply) for m in ms] == [(2, 2)]


def test_quiet_move_has_no_motifs() -> None:
    assert tag_line("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", ["e2e3"]) == []


def test_only_the_movers_moves_are_tagged() -> None:
    # Black's reply forks, but black is the opponent in this line
    fen = "4k3/8/8/8/8/8/8/R3K3 w - - 0 1"
    assert kinds(fen, ["a1a2", "e8e7"]) == []


def test_illegal_pv_move_raises() -> None:
    import pytest

    with pytest.raises(ValueError):
        tag_line("4k3/8/8/8/8/8/8/4K3 w - - 0 1", ["a1a8"])
