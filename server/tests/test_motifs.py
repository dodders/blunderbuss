import chess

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
    (m,) = [m for m in tag_line(fen, ["a1a8"]) if m.kind == "mate"]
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


# ---- phase 4 motifs


def test_double_check() -> None:
    # Nc7+ checks the king and uncovers the e-file rook: a double check
    fen = "4k3/8/4N3/8/8/8/8/4RK2 w - - 0 1"
    ms = tag_line(fen, ["e6c7"])
    assert "double_check" in [m.kind for m in ms]
    (m,) = [m for m in ms if m.kind == "double_check"]
    assert set(m.squares) == {"c7", "e1"}


def test_single_check_is_not_double_check() -> None:
    assert "double_check" not in kinds("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", ["a1a8"])


def test_discovered_attack_on_a_queen() -> None:
    # The knight leaves the e-file: the rook now attacks the queen on e7
    fen = "7k/4q3/8/8/4N3/8/8/K3R3 w - - 0 1"
    ms = [m for m in tag_line(fen, ["e4c3"]) if m.kind == "discovered_attack"]
    assert [m.squares for m in ms] == [("e1", "e7")]


def test_discovered_check_is_a_discovered_attack() -> None:
    fen = "4k3/8/8/8/4N3/8/8/K3R3 w - - 0 1"
    assert "discovered_attack" in kinds(fen, ["e4c3"])


def test_moving_the_attacker_itself_is_not_a_discovered_attack() -> None:
    fen = "4k3/8/8/8/8/8/8/R3K3 w - - 0 1"
    assert "discovered_attack" not in kinds(fen, ["a1a8"])


def test_attack_that_already_existed_is_not_discovered() -> None:
    fen = "4q2k/8/8/8/4N3/8/8/K3R3 w - - 0 1"  # e-file blocked by the knight, queen on e8
    ms = [m for m in tag_line(fen, ["e4c3"]) if m.kind == "discovered_attack"]
    assert [m.squares for m in ms] == [("e1", "e8")]
    # Same position with the rook already attacking along the file: nothing new
    assert "discovered_attack" not in kinds("4q2k/8/8/8/8/N7/8/K3R3 w - - 0 1", ["a3c4"])


def test_back_rank_mate() -> None:
    fen = "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"
    assert "back_rank_mate" in kinds(fen, ["a1a8"])


def test_mate_off_the_back_rank_is_not_back_rank_mate() -> None:
    # Queen mates a king on e4 in the open
    fen = "8/8/8/8/4k3/8/Q7/K1R5 w - - 0 1"
    ms = kinds(fen, ["c1c4"])
    assert "back_rank_mate" not in ms


def test_promotion() -> None:
    fen = "8/P3k3/8/8/8/8/8/4K3 w - - 0 1"
    (m,) = [m for m in tag_line(fen, ["a7a8q"]) if m.kind == "promotion"]
    assert m.squares == ("a8",) and m.detail == chess.QUEEN


def test_removal_of_the_defender() -> None:
    # Bxc6 removes the knight that defended the rook on e5... c6 knight guards e5? use a clear case:
    # black rook on d8 is defended only by the knight on f7; Rxf7 removes it and the rook hangs.
    fen = "3r2k1/5n2/8/8/8/8/8/3RKR2 w - - 0 1"
    ms = [m for m in tag_line(fen, ["f1f7"]) if m.kind == "removal_of_defender"]
    assert [m.squares for m in ms] == [("f7", "d8")]


def test_capturing_a_defender_that_leaves_nothing_loose_is_not_tagged() -> None:
    fen = "3r2k1/5n2/8/8/8/8/8/4KR2 w - - 0 1"  # nothing attacks d8 afterwards
    assert "removal_of_defender" not in kinds(fen, ["f1f7"])
