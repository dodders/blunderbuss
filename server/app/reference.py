"""Reference-set agreement: how often our move classification matches hand labels.

Reference games live in `fixtures/reference/` as `<name>.pgn` plus `<name>.labels.json`
(`{"labels": {"<ply>": "<label>"}}`, 1-based plies; only labelled plies are scored).
Phase 2 gate (PRD): at least 80% of labelled moves in the same category.
Run `python -m app.reference` to print the score and the mismatches.
"""

import asyncio
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .classification import Label
from .evals import Analyser
from .openings import is_book
from .review import review_game

GATE = 0.80
MIN_GAMES = 20
VALID = set(Label.__args__)  # type: ignore[attr-defined]
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "reference"


@dataclass(frozen=True)
class RefGame:
    name: str
    pgn: str
    labels: dict[int, str]


@dataclass
class Agreement:
    matched: int = 0
    total: int = 0
    mismatches: list[tuple[str, int, str, str]] = field(
        default_factory=list
    )  # game, ply, ref, ours
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)  # (reference, ours)

    @property
    def pct(self) -> float:
        return self.matched / self.total if self.total else 0.0

    def report(self) -> str:
        lines = [f"agreement {self.matched}/{self.total} = {self.pct:.1%}"]
        for (ref, ours), n in self.confusion.most_common(10):
            lines.append(f"  reference {ref:<10} ours {ours:<10} x{n}")
        return "\n".join(lines)


def load_reference(directory: Path = DEFAULT_DIR) -> list[RefGame]:
    games = []
    for pgn_path in sorted(directory.glob("*.pgn")):
        labels_path = pgn_path.with_suffix(".labels.json")
        if not labels_path.exists():
            continue
        raw = json.loads(labels_path.read_text())["labels"]
        for label in raw.values():
            if label not in VALID:
                raise ValueError(f"{labels_path.name}: unknown label {label!r}")
        games.append(
            RefGame(pgn_path.stem, pgn_path.read_text(), {int(k): v for k, v in raw.items()})
        )
    return games


def agreement(refs: list[RefGame], predicted: dict[str, dict[int, str]]) -> Agreement:
    out = Agreement()
    for g in refs:
        ours = predicted.get(g.name, {})
        for ply, ref in sorted(g.labels.items()):
            out.total += 1
            mine = ours.get(ply, "missing")
            if mine == ref:
                out.matched += 1
            else:
                out.mismatches.append((g.name, ply, ref, mine))
                out.confusion[(ref, mine)] += 1
    return out


async def review_labels(pgn: str, analyse: Analyser) -> dict[int, str]:
    result = await review_game(pgn, analyse, is_book=is_book)
    return {m.ply: m.classification for m in result.moves}


async def _main(directory: Path, depth: int) -> int:
    from .engine import MemoryCache, StockfishEngine, cached_analyser

    games = load_reference(directory)
    if not games:
        print(f"no labelled games in {directory}", file=sys.stderr)
        return 2
    engine = await StockfishEngine.start(threads=2, hash_mb=256)
    try:
        analyse = cached_analyser(engine, MemoryCache(), depth)
        predicted = {g.name: await review_labels(g.pgn, analyse) for g in games}
    finally:
        await engine.close()
    result = agreement(games, predicted)
    print(f"{len(games)} games ({engine.version}, depth {depth})")
    print(result.report())
    for game, ply, ref, ours in result.mismatches[:40]:
        print(f"  {game} ply {ply}: reference {ref}, ours {ours}")
    return 0 if result.pct >= GATE else 1


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIR
    sys.exit(asyncio.run(_main(folder, int(sys.argv[2]) if len(sys.argv) > 2 else 18)))
