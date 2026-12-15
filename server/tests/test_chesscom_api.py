import json
from pathlib import Path

import httpx

from app.chesscom import ChessComClient
from tests.conftest import PASSWORD, Env

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "chesscom"
BODIES = {
    "/pub/player/hana/games/archives": (FIX / "archives_hana.json").read_text(),
    "/pub/player/hana/games/2026/12": (FIX / "month_2026_12.json").read_text(),
    "/pub/player/hana/games/2026/11": (FIX / "month_2026_11.json").read_text(),
}


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def fake(env: Env, status: int | None = None) -> list[str]:
    paths: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        paths.append(req.url.path)
        if status:
            return httpx.Response(status)
        body = BODIES.get(req.url.path)
        return httpx.Response(200, text=body) if body else httpx.Response(404)

    async def sleep(_: float) -> None:
        return None

    def factory() -> ChessComClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return ChessComClient(http, contact="me@example.org", sleep=sleep, max_retries=1)

    env.client.app.state.chesscom_factory = factory  # type: ignore[attr-defined]
    return paths


def run_import(env: Env, h: dict[str, str], body: dict[str, object]) -> dict[str, object]:
    r = env.client.post("/api/v1/imports/chesscom", json=body, headers=h)
    assert r.status_code == 202, r.text
    state = env.client.portal.call(env.queue.get_state, r.json()["job_id"])  # type: ignore[union-attr]
    return state  # type: ignore[no-any-return]


def library(env: Env) -> list[dict[str, object]]:
    return env.client.get("/api/v1/games").json()["items"]  # type: ignore[no-any-return]


def test_import_recent_games_for_a_username_and_dedupe(env: Env) -> None:
    h = login(env)
    fake(env)
    state = run_import(env, h, {"username": "Hana", "max": 3})
    assert state["status"] == "done" and state["imported"] == 3
    games = library(env)
    assert len(games) == 3 and {g["source"] for g in games} == {"chesscom"}

    state = run_import(env, h, {"username": "hana", "max": 3})
    assert state["imported"] == 0 and state["duplicates"] == 3
    assert state["summary"] == "0 imported, 3 already in your library"


def test_import_a_game_by_url_with_the_players_username(env: Env) -> None:
    h = login(env)
    paths = fake(env)
    url = "https://www.chess.com/game/live/999999992"
    state = run_import(env, h, {"game": url, "username": "hana"})
    assert state["imported"] == 1
    (g,) = library(env)
    assert (g["white"], g["black"]) == ("lee", "hana")
    assert paths[-1] == "/pub/player/hana/games/2026/11"

    # known month: no archive scan
    paths.clear()
    run_import(env, h, {"game": url, "username": "hana", "month": "2026-11"})
    assert paths == ["/pub/player/hana/games/2026/11"]


def test_errors_are_reported_explicitly(env: Env) -> None:
    h = login(env)
    fake(env, 404)
    s = run_import(env, h, {"username": "ghost"})
    assert s["status"] == "failed" and "user not found" in str(s["error"]).lower()
    fake(env, 410)
    s = run_import(env, h, {"username": "hana"})
    assert s["status"] == "failed" and "no longer serves" in str(s["error"])
    fake(env, 429)
    s = run_import(env, h, {"username": "hana"})
    assert s["status"] == "failed" and "rate limit" in str(s["error"]).lower()
    fake(env)
    s = run_import(env, h, {"game": "https://www.chess.com/game/live/424242", "username": "hana"})
    assert s["status"] == "failed" and "not found" in str(s["error"]).lower()


def test_validation_auth_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/chesscom", json={"username": "hana"}).status_code == 401
    h = login(env)

    def post(body: dict[str, object], headers: dict[str, str] = h):  # type: ignore[no-untyped-def]
        return env.client.post("/api/v1/imports/chesscom", json=body, headers=headers)

    assert post({"username": "hana"}, {}).status_code == 403
    assert post({}).status_code == 422  # username is always needed
    assert post({"username": "bad name!"}).status_code == 422
    assert post({"username": "hana", "game": "https://example.com/x"}).status_code == 422
    assert post({"username": "hana", "month": "november"}).status_code == 422
    assert post({"username": "hana", "max": 201}).status_code == 422


def test_job_events_report_the_result(env: Env) -> None:
    h = login(env)
    fake(env)
    r = env.client.post("/api/v1/imports/chesscom", json={"username": "hana", "max": 2}, headers=h)
    with env.client.stream("GET", f"/api/v1/jobs/{r.json()['job_id']}/events") as s:
        data = [json.loads(ln[6:]) for ln in s.iter_lines() if ln.startswith("data: ")]
    assert data[-1]["status"] == "done" and data[-1]["imported"] == 2
