"""Tactical motif tagger over an engine line. Pure python-chess: no engine needed.

`tag_line(fen, pv)` replays `pv` (UCI moves) from `fen` and tags what the side to move at
the start does on its own plies: mate in N, hanging piece won, fork, pin, skewer.
Run it on the best line (a missed tactic) or, from the position after the played move, on
the opponent's punishing line (a tactic allowed).
"""

from dataclasses import dataclass

import chess

VALUE = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}
_BISHOP_DIRS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
_ROOK_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_DIRS = {
    chess.BISHOP: _BISHOP_DIRS,
    chess.ROOK: _ROOK_DIRS,
    chess.QUEEN: _BISHOP_DIRS + _ROOK_DIRS,
}


@dataclass(frozen=True)
class Motif:
    kind: str  # mate | hanging_piece | fork | pin | skewer
    ply: int  # index into the line of the mover's move that creates it
    squares: tuple[str, ...]  # key squares: the attacker first, then the targets
    detail: int | None  # mate: number of the mover's moves to mate


def _value(board: chess.Board, square: chess.Square) -> int:
    piece = board.piece_at(square)
    return VALUE[piece.piece_type] if piece else 0


def _fork(board: chess.Board, square: chess.Square, mover: chess.Color) -> tuple[str, ...] | None:
    """`board` is after the move. Targets: the king, a piece worth more, or an undefended piece."""
    piece = board.piece_at(square)
    if piece is None or piece.piece_type == chess.KING:
        return None
    targets = []
    for target in board.attacks(square):
        victim = board.piece_at(target)
        if victim is None or victim.color == mover:
            continue
        undefended = not board.is_attacked_by(not mover, target)
        if victim.piece_type == chess.KING or VALUE[victim.piece_type] > VALUE[piece.piece_type]:
            targets.append(target)
        elif undefended and VALUE[victim.piece_type] >= 3:
            targets.append(target)
    if len(targets) < 2:
        return None
    return (chess.square_name(square), *(chess.square_name(t) for t in sorted(targets)))


def _ray_motifs(
    board: chess.Board, square: chess.Square, mover: chess.Color
) -> list[tuple[str, tuple[str, ...]]]:
    """Pins and skewers by the slider on `square`: two enemy pieces on one ray from it."""
    piece = board.piece_at(square)
    if piece is None or piece.piece_type not in _DIRS:
        return []
    found: list[tuple[str, tuple[str, ...]]] = []
    for df, dr in _DIRS[piece.piece_type]:
        seen: list[chess.Square] = []
        f, r = chess.square_file(square) + df, chess.square_rank(square) + dr
        while 0 <= f < 8 and 0 <= r < 8 and len(seen) < 2:
            sq = chess.square(f, r)
            occupant = board.piece_at(sq)
            if occupant is not None:
                if occupant.color == mover:
                    break
                seen.append(sq)
            f, r = f + df, r + dr
        if len(seen) == 2:
            front, back = _value(board, seen[0]), _value(board, seen[1])
            names = tuple(chess.square_name(s) for s in (square, *seen))
            if back > front:
                found.append(("pin", names))
            elif front > back:
                found.append(("skewer", names))
    return found


def tag_line(fen: str, pv: list[str]) -> list[Motif]:
    board = chess.Board(fen)
    mover = board.turn
    motifs: list[Motif] = []
    for ply, uci in enumerate(pv):
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"illegal move {uci} at ply {ply} from {board.fen()}")
        is_mine = board.turn == mover
        victim = board.piece_at(move.to_square) if is_mine and board.is_capture(move) else None
        undefended_victim = (
            victim is not None
            and not board.is_en_passant(move)
            and VALUE[victim.piece_type] >= 3
            and not board.attackers(victim.color, move.to_square)
        )
        board.push(move)
        if not is_mine:
            continue
        if undefended_victim:
            motifs.append(Motif("hanging_piece", ply, (chess.square_name(move.to_square),), None))
        fork = _fork(board, move.to_square, mover)
        if fork:
            motifs.append(Motif("fork", ply, fork, None))
        for kind, squares in _ray_motifs(board, move.to_square, mover):
            motifs.append(Motif(kind, ply, squares, None))
        if board.is_checkmate():
            motifs.append(Motif("mate", ply, (chess.square_name(move.to_square),), ply // 2 + 1))
    return motifs
