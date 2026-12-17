import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.evals import Analyser
from tests.conftest import PASSWORD, Env
from tests.test_review import FOOLS, FOOLS_TABLE, scripted


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


class FakeHost:
    """Stands in for Stockfish: scripted evaluations, no process."""

    def __init__(self, analyse: Analyser) -> None:
        self.analyse = analyse
        self.busy = False
        self.presets: list[str] = []

    @asynccontextmanager
    async def session(self, preset: str) -> AsyncIterator[tuple[Analyser, str]]:
        self.presets.append(preset)
        yield self.analyse, "Stockfish test"


def use_host(env: Env, analyse: Analyser | None = None) -> FakeHost:
    host = FakeHost(analyse or scripted(FOOLS_TABLE))
    env.client.app.state.engine_host = host  # type: ignore[attr-defined]
    return host


def events(env: Env, headers: dict[str, str], body: dict[str, object]) -> list[dict]:  # type: ignore[type-arg]
    with env.client.stream("POST", "/api/v1/analysis", json=body, headers=headers) as s:
        assert s.status_code == 200
        return [json.loads(ln[6:]) for ln in s.iter_lines() if ln.startswith("data: ")]


def test_streams_progress_then_the_finished_review(env: Env) -> None:
    h = login(env)
    host = use_host(env)
    out = events(env, h, {"pgn": FOOLS, "preset": "quick"})
    assert host.presets == ["quick"]
    assert out[-1]["status"] == "done"
    assert all(e["status"] == "running" for e in out[:-1])
    progress = [e for e in out[:-1] if e["total"]]
    assert progress and progress[-1]["ply"] == progress[-1]["total"]
    review = out[-1]["review"]
    assert review["engine_version"] == "Stockfish test" and review["preset"] == "quick"
    assert [m["san"] for m in review["moves"]] == ["f3", "e5", "g4", "Qh4#"]
    assert review["moves"][2]["classification"] == "blunder"
    assert review["key_moments"] == [3]
    assert review["accuracy_white"] is not None


def test_engine_failure_is_reported_in_the_stream(env: Env) -> None:
    h = login(env)

    async def broken(fen: str):  # type: ignore[no-untyped-def]
        raise RuntimeError("engine died")

    use_host(env, broken)
    out = events(env, h, {"pgn": FOOLS})
    assert out[-1] == {"status": "failed", "error": "engine died"}


def test_nothing_is_stored(env: Env) -> None:
    h = login(env)
    use_host(env)
    events(env, h, {"pgn": FOOLS})
    assert env.client.get("/api/v1/reviews/1").status_code == 404


def test_requires_login_csrf_one_game_and_a_valid_preset(env: Env) -> None:
    use_host(env)
    assert env.client.post("/api/v1/analysis", json={"pgn": FOOLS}).status_code == 401
    h = login(env)
    assert env.client.post("/api/v1/analysis", json={"pgn": FOOLS}).status_code == 403
    post = lambda body: env.client.post("/api/v1/analysis", json=body, headers=h)  # noqa: E731
    assert post({"pgn": FOOLS, "preset": "ludicrous"}).status_code == 422
    assert post({"pgn": "not a pgn"}).status_code == 422
    assert post({"pgn": FOOLS + "\n\n" + FOOLS}).status_code == 422  # two games
