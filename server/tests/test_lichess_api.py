import json
from pathlib import Path

import httpx

from app.lichess import LichessClient
from tests.conftest import PASSWORD, Env

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "lichess"
GAME = (FIX / "game_aaaaaaaa.pgn").read_text()
NDJSON = (FIX / "user_gus.ndjson").read_text()


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def fake_lichess(env: Env, handler):  # type: ignore[no-untyped-def]
    async def sleep(_: float) -> None:
        return None

    def factory(token: str | None) -> LichessClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return LichessClient(http, token=token, sleep=sleep, max_retries=1)

    env.client.app.state.lichess_factory = factory  # type: ignore[attr-defined]


def run_import(env: Env, h: dict[str, str], body: dict[str, object]) -> dict[str, object]:
    r = env.client.post("/api/v1/imports/lichess", json=body, headers=h)
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]
    state = env.client.portal.call(env.queue.get_state, job_id)  # type: ignore[union-attr]
    assert state is not None
    return state  # type: ignore[no-any-return]


def games(env: Env) -> list[dict[str, object]]:
    return env.client.get("/api/v1/games").json()["items"]  # type: ignore[no-any-return]


def test_import_single_game_by_url(env: Env) -> None:
    h = login(env)
    paths: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        paths.append(req.url.path)
        return httpx.Response(200, text=GAME)

    fake_lichess(env, handler)
    state = run_import(env, h, {"game": "https://lichess.org/aaaaaaaa/white"})
    assert paths == ["/game/export/aaaaaaaa"]
    assert state["status"] == "done" and state["imported"] == 1 and state["summary"] == "1 imported"
    (g,) = games(env)
    assert (g["source"], g["white"], g["black"], g["opening"]) == (
        "lichess",
        "gus",
        "hana",
        "King's Pawn Game",
    )


def test_import_username_with_filters_and_dedupe(env: Env) -> None:
    h = login(env)
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text=NDJSON)

    fake_lichess(env, handler)
    body = {"username": "gus", "max": 3, "perf_type": "blitz", "rated": True}
    state = run_import(env, h, body)
    assert state["imported"] == 3 and len(games(env)) == 3
    assert seen[0].url.params["perfType"] == "blitz" and seen[0].url.params["max"] == "3"

    state = run_import(env, h, body)
    assert state["imported"] == 0 and state["duplicates"] == 3
    assert state["summary"] == "0 imported, 3 already in your library"
    assert len(games(env)) == 3


def test_same_game_via_pgn_paste_is_a_duplicate_of_the_lichess_import(env: Env) -> None:
    h = login(env)
    fake_lichess(env, lambda r: httpx.Response(200, text=GAME))
    run_import(env, h, {"game": "aaaaaaaa"})
    r = env.client.post("/api/v1/imports/pgn", data={"text": GAME}, headers=h)
    assert r.json()["duplicates"] == 1


def test_lichess_errors_fail_the_job_with_a_message(env: Env) -> None:
    h = login(env)
    fake_lichess(env, lambda r: httpx.Response(404))
    state = run_import(env, h, {"game": "zzzzzzzz"})
    assert state["status"] == "failed" and "could not find" in str(state["error"]).lower()

    fake_lichess(env, lambda r: httpx.Response(429))
    state = run_import(env, h, {"username": "gus"})
    assert state["status"] == "failed" and "rate limit" in str(state["error"]).lower()


def test_a_game_that_does_not_parse_is_reported_but_others_import(env: Env) -> None:
    h = login(env)
    bad = {"id": "dddddddd", "pgn": '[White "x"]\n\n1. e4 e5 2. Nf3 Nf3 *\n'}
    nd = NDJSON + json.dumps(bad) + "\n"
    fake_lichess(env, lambda r: httpx.Response(200, text=nd))
    state = run_import(env, h, {"username": "gus"})
    assert state["imported"] == 3 and len(state["errors"]) == 1  # type: ignore[arg-type]
    assert "1 failed" in str(state["summary"])


def test_validation_auth_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/lichess", json={"game": "aaaaaaaa"}).status_code == 401
    h = login(env)
    post = lambda body, headers=h: env.client.post(  # noqa: E731
        "/api/v1/imports/lichess", json=body, headers=headers
    )
    assert post({"game": "aaaaaaaa"}, {}).status_code == 403
    assert post({}).status_code == 422  # neither game nor username
    assert post({"game": "aaaaaaaa", "username": "gus"}).status_code == 422  # both
    assert post({"game": "https://example.com/x"}).status_code == 422
    assert post({"username": "bad name!"}).status_code == 422
    assert post({"username": "gus", "max": 0}).status_code == 422


def test_job_events_stream_reports_the_import_result(env: Env) -> None:
    h = login(env)
    fake_lichess(env, lambda r: httpx.Response(200, text=GAME))
    r = env.client.post("/api/v1/imports/lichess", json={"game": "aaaaaaaa"}, headers=h)
    job_id = r.json()["job_id"]
    with env.client.stream("GET", f"/api/v1/jobs/{job_id}/events") as s:
        data = [json.loads(ln[6:]) for ln in s.iter_lines() if ln.startswith("data: ")]
    assert data[-1]["status"] == "done" and data[-1]["imported"] == 1
