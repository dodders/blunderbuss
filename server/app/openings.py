"""Opening book from the lichess-org/chess-openings dataset (CC0), for the "book" label.

A position is "book" when it is the end of a named line, or an intermediate position of one
(so every move of a named line is book). Matching is on the position alone, so transpositions
count. Pure python-chess plus a bundled TSV: no engine, DB or network.
"""

import csv
import io
from functools import cache
from importlib import resources

import chess
import chess.pgn


def _key(fen: str) -> str:
    return chess.Board(fen).epd()  # position, side, castling, en passant; no move counters


@cache
def _book() -> dict[str, str]:
    """Position -> opening name, for every position along every named line."""
    text = resources.files("app").joinpath("data/openings.tsv").read_text(encoding="utf-8")
    book: dict[str, str] = {}
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        game = chess.pgn.read_game(io.StringIO(row["pgn"]))
        if game is None:
            continue
        board = game.board()
        for move in game.mainline_moves():
            board.push(move)
            # The most specific (longest) name wins at the end of its line; shorter lines
            # that pass through this position only fill it in if nothing named it yet.
            book.setdefault(board.epd(), row["name"])
        book[board.epd()] = row["name"]
    return book


def is_book(fen: str) -> bool:
    return _key(fen) in _book()


def opening_name(fen: str) -> str | None:
    return _book().get(_key(fen))
