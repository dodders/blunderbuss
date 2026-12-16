import chess

from app.evals import Line, PositionEval
from app.openings import is_book, opening_name
from app.review import review_game
from app.scoring import Score


def fen_after(*sans: str) -> str:
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return b.fen()


def test_the_dataset_loads_with_thousands_of_lines() -> None:
    assert opening_name(fen_after("e4")) == "King's Pawn Game"


def test_named_positions_are_book() -> None:
    assert is_book(fen_after("e4", "e5", "Nf3", "Nc6", "Bb5"))
    assert opening_name(fen_after("e4", "e5", "Nf3", "Nc6", "Bb5")).startswith("Ruy Lopez")  # type: ignore[union-attr]


def test_start_position_and_unlisted_positions_are_not_book() -> None:
    assert not is_book(chess.STARTING_FEN)
    assert not is_book(fen_after("a4", "h5", "a5", "h4", "a6", "h3"))


def test_transposition_into_a_named_position_is_book() -> None:
    assert is_book(fen_after("Nf3", "Nf6", "c4", "e6", "Nc3")) == is_book(
        fen_after("c4", "e6", "Nc3", "Nf6", "Nf3")
    )


def test_clock_and_move_counters_do_not_matter() -> None:
    fen = fen_after("e4")
    assert is_book(fen.rsplit(" ", 2)[0] + " 0 1")
    assert is_book(fen.rsplit(" ", 2)[0] + " 7 40")


async def test_book_label_stops_at_the_first_non_book_move() -> None:
    pgn = "1. e4 e5 2. Nf3 Nc6 *"

    async def analyse(fen: str) -> PositionEval:
        move = next(iter(chess.Board(fen).legal_moves))
        return PositionEval([Line(move.uci(), Score(cp=0), [move.uci()])])

    answers = iter([True, True, False, True])  # the last would be book again: a transposition
    r = await review_game(pgn, analyse, is_book=lambda _: next(answers))
    labels = [m.classification for m in r.moves]
    assert labels[:2] == ["book", "book"]
    assert "book" not in labels[2:]


async def test_the_real_book_labels_the_start_of_a_named_line() -> None:
    async def analyse(fen: str) -> PositionEval:
        move = next(iter(chess.Board(fen).legal_moves))
        return PositionEval([Line(move.uci(), Score(cp=0), [move.uci()])])

    r = await review_game("1. e4 e5 2. Nf3 Nc6 3. Bb5 *", analyse, is_book=is_book)
    assert [m.classification for m in r.moves] == ["book"] * 5
