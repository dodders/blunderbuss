"""PGN parsing and normalisation. Pure functions: no database, no engine."""

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date

import chess
import chess.pgn

MAX_BYTES = 5 * 1024 * 1024
MAX_GAMES = 200


class PgnLimitError(ValueError):
    """The input is over the size or game-count limit."""


@dataclass(frozen=True)
class ParsedGame:
    pgn: str
    white: str
    black: str
    white_elo: int | None
    black_elo: int | None
    result: str
    time_control: str | None
    eco: str | None
    opening: str | None
    played_at: date | None
    dedupe_hash: str
    ply_count: int


@dataclass(frozen=True)
class ParseError:
    game_number: int  # 1-based position in the file
    line: int  # 1-based line where the game starts
    move: str | None
    message: str


@dataclass
class ParseResult:
    games: list[ParsedGame] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)


def _int(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _date(value: str | None) -> date | None:
    m = re.fullmatch(r"(\d{4})\.(\d{2})\.(\d{2})", value or "")
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def _dedupe_hash(game: chess.pgn.Game, white: str, black: str, played_at: date | None) -> str:
    """Identity of a game: start position, mainline moves, players and date.

    Comments, clocks, variations, tag order and the event name do not matter.
    """
    ucis = " ".join(m.uci() for m in game.mainline_moves())
    key = "|".join(
        [
            game.board().fen(),
            ucis,
            white.strip().lower(),
            black.strip().lower(),
            played_at.isoformat() if played_at else "",
        ]
    )
    return hashlib.sha256(key.encode()).hexdigest()


def _failed_move(game: chess.pgn.Game) -> tuple[str | None, int]:
    board = game.board()
    for move in game.mainline_moves():
        board.push(move)
    detail = str(game.errors[0])
    m = re.search(r"san: '([^']+)'", detail) or re.search(r"token: '([^']+)'", detail)
    return (m[1] if m else None), board.fullmove_number


def parse_pgn(text: str) -> ParseResult:
    if len(text.encode()) > MAX_BYTES:
        raise PgnLimitError(f"PGN is larger than {MAX_BYTES // (1024 * 1024)} MB")
    result = ParseResult()
    handle = io.StringIO(text)
    number = 0
    while True:
        start = handle.tell()
        game = chess.pgn.read_game(handle)
        if game is None:
            break
        number += 1
        if number > MAX_GAMES:
            raise PgnLimitError(f"PGN has more than {MAX_GAMES} games")
        while start < len(text) and text[start].isspace():
            start += 1
        line = text.count("\n", 0, start) + 1

        if game.errors:
            move, move_number = _failed_move(game)
            what = f"Illegal move {move}" if move else "Unreadable move text"
            result.errors.append(
                ParseError(number, line, move, f"{what} at move {move_number}: game not imported")
            )
            continue
        ply_count = sum(1 for _ in game.mainline_moves())
        if ply_count == 0:
            result.errors.append(ParseError(number, line, None, "No moves found: not a PGN game"))
            continue

        h = game.headers
        white, black = h.get("White", "?"), h.get("Black", "?")
        played_at = _date(h.get("Date"))
        exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
        result.games.append(
            ParsedGame(
                pgn=game.accept(exporter),
                white=white,
                black=black,
                white_elo=_int(h.get("WhiteElo")),
                black_elo=_int(h.get("BlackElo")),
                result=h.get("Result", "*"),
                time_control=h.get("TimeControl"),
                eco=h.get("ECO"),
                opening=h.get("Opening"),
                played_at=played_at,
                dedupe_hash=_dedupe_hash(game, white, black, played_at),
                ply_count=ply_count,
            )
        )
    return result
