import asyncio
import json

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.engine import MemoryCache
from app.queue import MemoryQueue
from app.reviews import job_event_stream
from app.worker import process_job
from tests.conftest import PASSWORD, Env
from tests.test_review import FOOLS, FOOLS_TABLE, scripted


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def import_game(env: Env, headers: dict[str, str], pgn: str = FOOLS) -> int:
    r = env.client.post("/api/v1/imports/pgn", data={"text": pgn}, headers=headers)
    gid: int = r.json()["imported"][0]
    return gid


def start(env: Env, headers: dict[str, str], gid: int, preset: str = "standard"):  # type: ignore[no-untyped-def]
    return env.client.post(f"/api/v1/games/{gid}/reviews", json={"preset": preset}, headers=headers)


def run_worker(env: Env, analyse=None) -> None:  # type: ignore[no-untyped-def]
    """Process everything queued, using a scripted analyser instead of Stockfish."""
    analyse = analyse or scripted(FOOLS_TABLE)
    factory = async_sessionmaker(env.engine, expire_on_commit=False)

    async def go() -> None:
        while (job := await env.queue.dequeue(timeout=0.01)) is not None:
            await process_job(job, env.queue, factory, analyse, "Stockfish test")

    env.client.portal.call(go)  # type: ignore[union-attr]


def test_start_review_queues_a_job_and_returns_202(env: Env) -> None:
    h = login(env)
    gid = import_game(env, h)
    r = start(env, h, gid)
    assert r.status_code == 202
    body = r.json()
    review = env.client.get(f"/api/v1/reviews/{body['review_id']}").json()
    assert review["status"] == "queued" and review["moves"] == []
    state = env.client.portal.call(env.queue.get_state, body["job_id"])  # type: ignore[union-attr]
    assert state["status"] == "queued"


def test_start_requires_login_csrf_valid_preset_and_own_game(env: Env) -> None:
    h = login(env, "a@example.com")
    gid = import_game(env, h)
    assert start(env, {}, gid).status_code == 403
    assert start(env, h, gid, "ludicrous").status_code == 422
    assert start(env, h, 9999).status_code == 404
    env.client.post("/api/v1/auth/logout", headers=h)
    hb = login(env, "b@example.com")
    assert start(env, hb, gid).status_code == 404  # someone else's game


def test_worker_completes_the_review_and_api_serves_it(env: Env) -> None:
    h = login(env)
    body = start(env, h, import_game(env, h)).json()
    run_worker(env)
    review = env.client.get(f"/api/v1/reviews/{body['review_id']}").json()
    assert review["status"] == "done"
    assert review["engine_version"] == "Stockfish test" and review["preset"] == "standard"
    assert review["accuracy_white"] < review["accuracy_black"]
    assert [m["san"] for m in review["moves"]] == ["f3", "e5", "g4", "Qh4#"]
    g4 = review["moves"][2]
    assert g4["classification"] == "blunder" and "Qh4#" in g4["explanation"]
    assert g4["eval_after"] == {"mate": -1} and g4["best_pv"][0] == "e2e4"
    assert review["key_moments"] == [3]


def test_reviews_are_private_to_their_owner(env: Env) -> None:
    ha = login(env, "a@example.com")
    body = start(env, ha, import_game(env, ha)).json()
    env.client.post("/api/v1/auth/logout", headers=ha)
    login(env, "b@example.com")
    assert env.client.get(f"/api/v1/reviews/{body['review_id']}").status_code == 404
    assert env.client.get(f"/api/v1/jobs/{body['job_id']}/events").status_code == 404


def test_failed_job_marks_the_review_failed_with_a_reason(env: Env) -> None:
    h = login(env)
    body = start(env, h, import_game(env, h)).json()

    async def boom(fen: str):  # type: ignore[no-untyped-def]
        raise RuntimeError("engine crashed")

    run_worker(env, boom)
    review = env.client.get(f"/api/v1/reviews/{body['review_id']}").json()
    assert review["status"] == "failed"
    state = env.client.portal.call(env.queue.get_state, body["job_id"])  # type: ignore[union-attr]
    assert state["status"] == "failed" and "engine crashed" in state["error"]


def sse_events(env: Env, job_id: str) -> list[dict[str, object]]:
    events = []
    with env.client.stream("GET", f"/api/v1/jobs/{job_id}/events") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_sse_replays_state_and_closes_when_done(env: Env) -> None:
    h = login(env)
    body = start(env, h, import_game(env, h)).json()
    run_worker(env)
    events = sse_events(env, body["job_id"])
    assert events[-1]["status"] == "done"
    assert events[-1]["review_id"] == body["review_id"]


def test_progress_is_published_per_position(env: Env) -> None:
    h = login(env)
    start(env, h, import_game(env, h))
    seen: list[tuple[object, object]] = []
    real = env.queue.set_state

    async def spy(job_id, state):  # type: ignore[no-untyped-def]
        seen.append((state["status"], state.get("ply")))
        await real(job_id, state)

    env.queue.set_state = spy  # type: ignore[method-assign]
    run_worker(env)
    assert seen[0][0] == "running"
    assert [s for s in seen if s[0] == "running" and s[1]][-1] == ("running", 5)
    assert seen[-1][0] == "done"


async def test_sse_stream_sends_heartbeats_then_progress_then_closes() -> None:
    # TestClient buffers whole responses, so drive the stream generator directly.
    queue = MemoryQueue()
    first = {"status": "queued", "user_id": 1}
    await queue.set_state("j", first)
    out: list[str] = []

    async def consume() -> None:
        async for chunk in job_event_stream(queue, "j", first, heartbeat=0.02):
            out.append(chunk)

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.15)
    await queue.set_state("j", {"status": "running", "ply": 2, "total": 5, "user_id": 1})
    await queue.set_state("j", {"status": "done", "ply": 5, "total": 5, "user_id": 1})
    await asyncio.wait_for(task, 2)
    assert out[0].startswith("data: ") and '"queued"' in out[0]
    assert sum(1 for c in out if c.startswith(": heartbeat")) >= 2
    assert '"running"' in out[-2] and '"done"' in out[-1]


def test_rereview_with_cache_does_not_call_the_engine_again(env: Env) -> None:
    from app.engine import cached_analyser

    class FakeEngine:
        version = "fake"

        def __init__(self) -> None:
            self.calls = 0

        async def analyse(self, fen: str, depth: int, multipv: int = 3):  # type: ignore[no-untyped-def]
            self.calls += 1
            return await scripted(FOOLS_TABLE)(fen)

    engine = FakeEngine()
    analyse = cached_analyser(engine, MemoryCache(), 18)  # type: ignore[arg-type]
    h = login(env)
    gid = import_game(env, h)
    start(env, h, gid)
    run_worker(env, analyse)
    first = engine.calls
    start(env, h, gid)
    run_worker(env, analyse)
    assert first == 4 and engine.calls == first
