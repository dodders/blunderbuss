"""Template explanations built only from computed facts. Pure: no engine, no database.

Every sentence is gated on a fact (a motif, a best move, an evaluation). Nothing is said that
the engine line or the tagger did not produce. Wording varies with the ply number so
repeated motifs do not read identically, but a given game always renders the same text.
"""

from dataclasses import dataclass, field

from .motifs import Motif

_HEADLINES = {
    "brilliant": "{san} is brilliant.",
    "great": "{san} is a great move.",
    "best": "{san} is the best move.",
    "excellent": "{san} is an excellent move.",
    "good": "{san} is a good move.",
    "book": "{san} is a book move.",
    "inaccuracy": "{san} is an inaccuracy.",
    "mistake": "{san} is a mistake.",
    "miss": "{san} is a miss.",
    "blunder": "{san} is a blunder.",
    "forced": "{san} is forced: it is the only legal move.",
}
_KINDS_NEEDING_NOTHING = ("brilliant", "great", "best", "excellent", "good", "book", "forced")


@dataclass(frozen=True)
class ExplainFacts:
    san: str
    label: str
    ply: int = 0
    best_san: str | None = None
    best_edge: float | None = None  # pawns after the best move, from the mover's side
    best_mate: int | None = None  # mover mates in N after the best move
    missed: list[Motif] = field(default_factory=list)  # motifs on the best line
    allowed: list[Motif] = field(default_factory=list)  # motifs on the opponent's reply line
    punish_san: str | None = None  # the opponent's best reply
    piece_lost: str | None = None  # e.g. "knight": material lost on the line, if computed


_PRIORITY = {
    "back_rank_mate": 0,
    "mate": 1,
    "double_check": 2,
    "fork": 3,
    "discovered_attack": 4,
    "skewer": 5,
    "pin": 6,
    "removal_of_defender": 7,
    "hanging_piece": 8,
    "promotion": 9,
}


def _ranked(motifs: list[Motif]) -> list[Motif]:
    return sorted(motifs, key=lambda m: _PRIORITY.get(m.kind, 99))


def _pick(options: list[str], ply: int) -> str:
    return options[ply % len(options)]


def _target_piece(sq: str) -> str:
    return f"the piece on {sq}"


def _allowed(m: Motif, reply: str | None, ply: int) -> str | None:
    who = reply or "the reply"
    if m.kind == "mate":
        return f"It allows {who}, which is mate in {m.detail}."
    if m.kind == "fork":
        a, b = _target_piece(m.squares[1]), _target_piece(m.squares[2])
        return f"It allows {who}, which forks {a} and {b}."
    if m.kind == "pin":
        return f"It allows {who}, which pins {_target_piece(m.squares[1])}."
    if m.kind == "skewer":
        return f"It allows {who}, which skewers {_target_piece(m.squares[1])}."
    if m.kind == "hanging_piece":
        return f"It leaves the piece on {m.squares[0]} hanging to {who}."
    if m.kind == "back_rank_mate":
        return f"It allows {who}, a back-rank mate."
    if m.kind == "double_check":
        return f"It allows {who}, a double check."
    if m.kind == "discovered_attack":
        return f"It allows {who}, a discovered attack on {_target_piece(m.squares[1])}."
    if m.kind == "removal_of_defender":
        return f"It allows {who}, which removes the defender of {_target_piece(m.squares[1])}."
    if m.kind == "promotion":
        return f"It allows {who}, which promotes a pawn on {m.squares[0]}."
    return None


def _missed(m: Motif, ply: int) -> str | None:
    if m.kind == "mate":
        return _pick([f"Missed mate in {m.detail}.", f"There was a mate in {m.detail}."], ply)
    if m.kind == "fork":
        return _pick(["Missed fork.", "A fork was available."], ply)
    if m.kind == "pin":
        return _pick(["Missed pin.", "A pin was available."], ply)
    if m.kind == "skewer":
        return _pick(["Missed skewer.", "A skewer was available."], ply)
    if m.kind == "hanging_piece":
        return f"It missed the undefended piece on {m.squares[0]}."
    if m.kind == "back_rank_mate":
        return "Missed a back-rank mate."
    if m.kind == "double_check":
        return _pick(["Missed a double check.", "A double check was available."], ply)
    if m.kind == "discovered_attack":
        return _pick(["Missed a discovered attack.", "A discovered attack was available."], ply)
    if m.kind == "removal_of_defender":
        return f"Missed removing the defender of {_target_piece(m.squares[1])}."
    if m.kind == "promotion":
        return "Missed a promotion."
    return None


def _edge(edge: float) -> str:
    if abs(edge) <= 0.3:
        return "equalising"
    if edge > 0:
        return f"keeping a {edge:.1f}-pawn edge"
    return f"limiting the damage to a {abs(edge):.1f}-pawn deficit"


def explain(f: ExplainFacts) -> str:
    parts = [_HEADLINES[f.label].format(san=f.san)]
    if f.label in _KINDS_NEEDING_NOTHING:
        return parts[0]
    if f.piece_lost:
        parts.append(f"It loses a {f.piece_lost}.")
    for m in _ranked(f.allowed):
        s = _allowed(m, f.punish_san, f.ply)
        if s:
            parts.append(s)
            break
    for m in _ranked(f.missed):
        s = _missed(m, f.ply)
        if s:
            parts.append(s)
            break
    if f.best_san:
        if f.best_mate is not None:
            parts.append(f"Best was {f.best_san}, leading to mate in {f.best_mate}.")
        elif f.best_edge is not None:
            parts.append(f"Best was {f.best_san}, {_edge(f.best_edge)}.")
        else:
            parts.append(f"Best was {f.best_san}.")
    return " ".join(parts)
