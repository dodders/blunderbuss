from datetime import date
from pathlib import Path

import pytest

from app.pgn import MAX_BYTES, MAX_GAMES, PgnLimitError, parse_pgn

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "pgn"


def read(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_single_game_headers() -> None:
    result = parse_pgn(read("single.pgn"))
    assert result.errors == []
    (g,) = result.games
    assert (g.white, g.black, g.result) == ("Alice", "Bob", "1-0")
    assert (g.white_elo, g.black_elo) == (1650, 1580)
    assert g.time_control == "600+5"
    assert (g.eco, g.opening) == ("C50", "Italian Game")
    assert g.played_at == date(2026, 11, 14)
    assert g.ply_count == 33


def test_comments_clocks_and_variations_are_kept() -> None:
    (g,) = parse_pgn(read("annotated.pgn")).games
    assert "[%clk 0:10:00]" in g.pgn
    assert "Develops." in g.pgn
    assert "(2. Bc4 Nf6)" in g.pgn.replace("( ", "(").replace(" )", ")")
    assert g.ply_count == 5  # variations do not count


def test_custom_start_position_is_supported() -> None:
    (g,) = parse_pgn(read("custom_start.pgn")).games
    assert g.ply_count == 5
    assert '[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]' in g.pgn


def test_multi_game_file() -> None:
    result = parse_pgn(read("multi.pgn"))
    assert [g.white for g in result.games] == ["Gus", "Ivy", "Kim"]
    assert len({g.dedupe_hash for g in result.games}) == 3


def test_bad_game_is_reported_with_line_and_move_and_others_still_import() -> None:
    result = parse_pgn(read("one_bad.pgn"))
    assert [g.white for g in result.games] == ["Mia"]
    (err,) = result.errors
    assert err.game_number == 2
    assert err.move == "Nf3"
    assert err.line == 9  # the line where the second game's tag section starts
    assert "move 2" in err.message and "illegal" in err.message.lower()


def test_garbage_text_yields_error_not_exception() -> None:
    result = parse_pgn("this is not a pgn")
    assert result.games == []
    assert len(result.errors) == 1


def test_empty_input() -> None:
    result = parse_pgn("  \n ")
    assert result.games == [] and result.errors == []


def test_dedupe_hash_ignores_comments_formatting_and_tag_order() -> None:
    a = parse_pgn(read("single.pgn")).games[0]
    stripped = "\n".join(
        line for line in read("single.pgn").splitlines() if not line.startswith("[Event")
    )
    reformatted = stripped.replace(" 1-0", " { a comment } 1-0")
    b = parse_pgn(reformatted).games[0]
    assert a.dedupe_hash == b.dedupe_hash


def test_dedupe_hash_differs_by_players_date_and_moves() -> None:
    base = read("single.pgn")
    h = parse_pgn(base).games[0].dedupe_hash
    assert parse_pgn(base.replace('"Bob"', '"Rob"')).games[0].dedupe_hash != h
    assert parse_pgn(base.replace("2026.11.14", "2026.11.15")).games[0].dedupe_hash != h
    assert parse_pgn(base.replace("17. Qh5+", "17. Qg4")).games[0].dedupe_hash != h


def test_unknown_date_and_missing_headers_are_none() -> None:
    (g,) = parse_pgn('[Date "????.??.??"]\n[White "A"]\n\n1. e4 *').games
    assert g.played_at is None and g.black == "?" and g.white_elo is None


def test_size_and_game_count_limits() -> None:
    with pytest.raises(PgnLimitError):
        parse_pgn("x" * (MAX_BYTES + 1))
    many = "\n\n".join(f'[White "p{i}"]\n\n1. e4 *' for i in range(MAX_GAMES + 1))
    with pytest.raises(PgnLimitError):
        parse_pgn(many)
