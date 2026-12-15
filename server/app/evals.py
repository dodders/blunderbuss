"""Engine result types shared by the engine wrapper, the cache and the review pipeline."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .scoring import Score


@dataclass(frozen=True)
class Line:
    move: str  # first move of the line, UCI
    score: Score  # White's point of view
    pv: list[str]  # principal variation in UCI, starting with `move`


@dataclass(frozen=True)
class PositionEval:
    lines: list[Line]  # best first (MultiPV); empty for a finished game
    terminal_score: Score | None = None  # set only for a finished game (mate or draw)


Analyser = Callable[[str], Awaitable[PositionEval]]  # FEN -> evaluation


def score_to_json(s: Score) -> dict[str, int]:
    return {"cp": s.cp} if s.cp is not None else {"mate": int(s.mate or 0)}


def score_from_json(d: dict[str, Any]) -> Score:
    return Score(cp=d["cp"]) if "cp" in d else Score(mate=d["mate"])


def eval_to_json(e: PositionEval) -> list[dict[str, Any]]:
    return [{"move": ln.move, "score": score_to_json(ln.score), "pv": ln.pv} for ln in e.lines]


def eval_from_json(data: list[dict[str, Any]]) -> PositionEval:
    return PositionEval([Line(d["move"], score_from_json(d["score"]), list(d["pv"])) for d in data])
