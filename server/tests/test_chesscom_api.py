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


def post(env: Env, body: dict[str, object], headers: dict[str, str]):  # type: ignore[no-untyped-def]
    return env.client.post("/api/v1/imports/chesscom", json=body, headers=headers)


def test_lists_the_recent_games_for_a_username_without_storing_them(env: Env) -> None:
    h = login(env)
    fake(env)
    r = post(env, {"username": "Hana"}, h)
    assert r.status_code == 200
    body = r.json()
    assert len(body["games"]) == 4 and body["errors"] == []
    g = body["games"][0]
    assert {"white", "black", "result", "played_at", "ply_count", "pgn"} <= set(g)
    assert "1." in g["pgn"]
    # picking is stateless: asking again gives the same list, nothing is saved
    assert post(env, {"username": "hana"}, h).json()["games"] == body["games"]


def test_provider_errors_are_reported_explicitly(env: Env) -> None:
    h = login(env)
    fake(env, 404)
    r = post(env, {"username": "ghost"}, h)
    assert r.status_code == 502 and "user not found" in r.json()["detail"].lower()
    fake(env, 410)
    assert "no longer serves" in post(env, {"username": "hana"}, h).json()["detail"]
    fake(env, 429)
    assert "rate limit" in post(env, {"username": "hana"}, h).json()["detail"].lower()


def test_validation_auth_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/chesscom", json={"username": "hana"}).status_code == 401
    h = login(env)
    assert post(env, {"username": "hana"}, {}).status_code == 403
    assert post(env, {}, h).status_code == 422
    assert post(env, {"username": "bad name!"}, h).status_code == 422
