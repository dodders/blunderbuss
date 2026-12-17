"""Stockfish over UCI (python-chess) plus a position cache. Not pure: needs the binary."""

import asyncio
import shutil
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Protocol

import chess
import chess.engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .evals import Analyser, Line, PositionEval, eval_from_json, eval_to_json
from .models import PositionCache
from .scoring import Score

PRESET_DEPTH = {"quick": 14, "standard": 18, "deep": 22}
MULTIPV = 3


def find_stockfish() -> str | None:
    return shutil.which("stockfish") or shutil.which("stockfish", path="/usr/games")


def _score(pov: chess.engine.PovScore) -> Score:
    white = pov.white()
    mate = white.mate()
    return Score(mate=mate) if mate is not None else Score(cp=white.score())


class StockfishEngine:
    def __init__(
        self, engine: chess.engine.UciProtocol, version: str, move_time_s: float | None = None
    ) -> None:
        self._engine = engine
        self.version = version
        self.move_time_s = move_time_s or None  # None or 0: depth only

    @classmethod
    async def start(
        cls,
        path: str | None = None,
        threads: int = 1,
        hash_mb: int = 64,
        move_time_s: float | None = None,
    ) -> "StockfishEngine":
        exe = path or find_stockfish()
        if exe is None:
            raise FileNotFoundError("stockfish binary not found")
        _, engine = await chess.engine.popen_uci(exe)
        await engine.configure({"Threads": threads, "Hash": hash_mb})
        return cls(engine, str(engine.id.get("name", "stockfish")), move_time_s)

    async def analyse(self, fen: str, depth: int, multipv: int = MULTIPV) -> PositionEval:
        board = chess.Board(fen)
        infos: Any = await self._engine.analyse(
            board, chess.engine.Limit(depth=depth, time=self.move_time_s), multipv=multipv
        )
        lines = []
        for info in infos:
            pv = [m.uci() for m in info.get("pv", [])]
            if pv and "score" in info:
                lines.append(Line(pv[0], _score(info["score"]), pv))
        return PositionEval(lines)

    async def close(self) -> None:
        await self._engine.quit()


class PositionCacheStore(Protocol):
    async def get(
        self, fen: str, version: str, depth: int, multipv: int
    ) -> PositionEval | None: ...

    async def put(
        self, fen: str, version: str, depth: int, multipv: int, value: PositionEval
    ) -> None: ...


class MemoryCache:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str, int, int], PositionEval] = {}

    async def get(self, fen: str, version: str, depth: int, multipv: int) -> PositionEval | None:
        return self.data.get((fen, version, depth, multipv))

    async def put(
        self, fen: str, version: str, depth: int, multipv: int, value: PositionEval
    ) -> None:
        self.data[(fen, version, depth, multipv)] = value


class DbCache:
    """Postgres-backed cache keyed by FEN + engine version + depth + MultiPV."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    async def get(self, fen: str, version: str, depth: int, multipv: int) -> PositionEval | None:
        async with self.factory() as db:
            row = await db.get(PositionCache, (fen, version, depth, multipv))
            return eval_from_json(row.lines_json) if row else None

    async def put(
        self, fen: str, version: str, depth: int, multipv: int, value: PositionEval
    ) -> None:
        async with self.factory() as db:
            await db.merge(
                PositionCache(
                    fen=fen,
                    engine_version=version,
                    depth=depth,
                    multipv=multipv,
                    lines_json=eval_to_json(value),
                    created_at=datetime.now(UTC),
                )
            )
            await db.commit()


def cached_analyser(
    engine: StockfishEngine,
    cache: PositionCacheStore,
    depth: int,
    multipv: int = MULTIPV,
    on_miss: Callable[[], None] | None = None,
) -> Analyser:
    async def analyse(fen: str) -> PositionEval:
        hit = await cache.get(fen, engine.version, depth, multipv)
        if hit is not None:
            return hit
        if on_miss:
            on_miss()
        result = await engine.analyse(fen, depth, multipv)
        await cache.put(fen, engine.version, depth, multipv, result)
        return result

    return analyse


class EngineHost:
    """One Stockfish process, started on first use and shared by every request. Analyses run one
    at a time (`session` holds a lock), so extra requests wait their turn."""

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        threads: int = 1,
        hash_mb: int = 256,
        depths: Mapping[str, int] | None = None,
        multipv: int = MULTIPV,
        move_time_s: float | None = None,
    ) -> None:
        self._cache = DbCache(factory)
        self._depths = dict(depths or PRESET_DEPTH)
        self._multipv = multipv
        self._move_time_s = move_time_s
        self._threads = threads
        self._hash_mb = hash_mb
        self._engine: StockfishEngine | None = None
        self._lock = asyncio.Lock()

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    @asynccontextmanager
    async def session(self, preset: str) -> AsyncIterator[tuple[Analyser, str]]:
        async with self._lock:
            if self._engine is None:
                self._engine = await StockfishEngine.start(
                    threads=self._threads, hash_mb=self._hash_mb, move_time_s=self._move_time_s
                )
            engine = self._engine
            try:
                analyser = cached_analyser(engine, self._cache, self._depths[preset], self._multipv)
                yield analyser, engine.version
            except asyncio.CancelledError:
                # A cancelled search leaves the engine mid-command; start fresh next time.
                self._engine = None
                await engine.close()
                raise

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.close()
            self._engine = None
