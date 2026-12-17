"""Engine settings: defaults, preset depths and the per-position time cap."""

import chess
import pytest

from app.config import Settings
from app.engine import StockfishEngine, find_stockfish


def test_defaults() -> None:
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.engine_threads == 3
    assert s.default_preset == "quick"
    assert 0 < s.engine_move_time_s <= 10
    assert list(s.preset_depths().values()) == [14, 18, 22]


def test_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENGINE_DEPTH_QUICK", "10")
    monkeypatch.setenv("ENGINE_MOVE_TIME_S", "0")
    monkeypatch.setenv("ENGINE_MULTIPV", "1")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert (s.preset_depths()["quick"], s.engine_move_time_s, s.engine_multipv) == (10, 0, 1)


def test_rejects_nonsense(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENGINE_MULTIPV", "0")
    with pytest.raises(ValueError):
        Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.skipif(find_stockfish() is None, reason="stockfish not installed")
async def test_time_cap_stops_a_deep_search_early() -> None:
    engine = await StockfishEngine.start(threads=1, hash_mb=16, move_time_s=0.2)
    try:
        import time

        t = time.monotonic()
        result = await engine.analyse(chess.STARTING_FEN, depth=40, multipv=3)
        assert time.monotonic() - t < 3  # depth 40 would take far longer
        assert len(result.lines) == 3
    finally:
        await engine.close()
