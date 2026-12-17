import json
from pathlib import Path

import httpx

from app.lichess import LichessClient
from tests.conftest import PASSWORD, Env

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "lichess"
NDJSON = (FIX / "user_gus.ndjson").read_text()


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def fake_lichess(env: Env, handler):  # type: ignore[no-untyped-def]
    async def sleep(_: float) -> None:
        return None

    def factory() -> LichessClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return LichessClient(http, sleep=sleep, max_retries=1)

    env.client.app.state.lichess_factory = factory  # type: ignore[attr-defined]


def post(env: Env, body: dict[str, object], headers: dict[str, str]):  # type: ignore[no-untyped-def]
    return env.client.post("/api/v1/imports/lichess", json=body, headers=headers)


def test_lists_the_last_20_games_for_a_username(env: Env) -> None:
    h = login(env)
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text=NDJSON)

    fake_lichess(env, handler)
    r = post(env, {"username": "gus"}, h)
    assert r.status_code == 200
    (req,) = seen
    assert req.url.path == "/api/games/user/gus" and req.url.params["max"] == "20"
    body = r.json()
    assert len(body["games"]) == 3 and body["errors"] == []
    g = body["games"][0]
    assert g["white"] and g["pgn"] and g["source_game_id"]


def test_a_game_that_does_not_parse_is_reported_but_the_rest_are_listed(env: Env) -> None:
    h = login(env)
    bad = {"id": "dddddddd", "pgn": '[White "x"]\n\n1. e4 e5 2. Nf3 Nf3 *\n'}
    fake_lichess(env, lambda r: httpx.Response(200, text=NDJSON + json.dumps(bad) + "\n"))
    body = post(env, {"username": "gus"}, h).json()
    assert len(body["games"]) == 3 and len(body["errors"]) == 1
    assert body["errors"][0]["source_game_id"] == "dddddddd"


def test_rate_limit_and_missing_user_are_reported(env: Env) -> None:
    h = login(env)
    fake_lichess(env, lambda r: httpx.Response(429))
    r = post(env, {"username": "gus"}, h)
    assert r.status_code == 502 and "rate limit" in r.json()["detail"].lower()


def test_validation_auth_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/lichess", json={"username": "gus"}).status_code == 401
    h = login(env)
    assert post(env, {"username": "gus"}, {}).status_code == 403
    assert post(env, {}, h).status_code == 422
    assert post(env, {"username": "bad name!"}, h).status_code == 422
