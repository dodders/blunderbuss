from datetime import UTC, datetime
from pathlib import Path

import httpx
from sqlalchemy import select

from app.chesscom import ChessComClient
from app.lichess import LichessClient
from app.models import LinkedAccount
from tests.conftest import PASSWORD, Env

FIX = Path(__file__).resolve().parents[2] / "fixtures"
NDJSON = (FIX / "lichess" / "user_gus.ndjson").read_text()
BODIES = {
    "/pub/player/hana/games/archives": (FIX / "chesscom" / "archives_hana.json").read_text(),
    "/pub/player/hana/games/2026/12": (FIX / "chesscom" / "month_2026_12.json").read_text(),
    "/pub/player/hana/games/2026/11": (FIX / "chesscom" / "month_2026_11.json").read_text(),
}


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def state(env: Env, job_id: str) -> dict[str, object]:
    s = env.client.portal.call(env.queue.get_state, job_id)  # type: ignore[union-attr]
    return s  # type: ignore[no-any-return]


def fake_lichess(env: Env, seen: list[httpx.Request], tokens: list[str | None]) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text=NDJSON)

    def factory(token: str | None) -> LichessClient:
        tokens.append(token)
        return LichessClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)), token=token)

    env.client.app.state.lichess_factory = factory  # type: ignore[attr-defined]


def fake_chesscom(env: Env, paths: list[str]) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        paths.append(req.url.path)
        body = BODIES.get(req.url.path)
        return httpx.Response(200, text=body) if body else httpx.Response(404)

    env.client.app.state.chesscom_factory = lambda: ChessComClient(  # type: ignore[attr-defined]
        httpx.AsyncClient(transport=httpx.MockTransport(handler)), contact="me@example.org"
    )


def test_settings_have_defaults_and_validate_and_merge(env: Env) -> None:
    h = login(env)
    assert env.client.get("/api/v1/settings").status_code == 200
    r = env.client.get("/api/v1/settings").json()
    assert r["preferences"]["default_preset"] == "standard"
    assert r["preferences"]["auto_review"] == "off"
    assert r["accounts"] == {"lichess": None, "chesscom": None}
    r = env.client.put(
        "/api/v1/settings",
        json={"preferences": {"default_preset": "deep", "sound": False}},
        headers=h,
    )
    assert r.status_code == 200
    r = env.client.put(
        "/api/v1/settings", json={"preferences": {"board_theme": "green"}}, headers=h
    )
    prefs = r.json()["preferences"]
    assert prefs["default_preset"] == "deep" and prefs["sound"] is False  # merged, not replaced
    assert prefs["board_theme"] == "green"
    for bad in ({"default_preset": "ludicrous"}, {"auto_review": "sometimes"}, {"nope": 1}):
        r = env.client.put("/api/v1/settings", json={"preferences": bad}, headers=h)
        assert r.status_code == 422
    assert env.client.put("/api/v1/settings", json={"preferences": {}}).status_code == 403


def test_settings_are_private_to_each_user(env: Env) -> None:
    h = login(env)
    env.client.put("/api/v1/settings", json={"preferences": {"sound": False}}, headers=h)
    env.client.post("/api/v1/auth/logout", headers=h)
    login(env, "b@example.com")
    assert env.client.get("/api/v1/settings").json()["preferences"]["sound"] is True


def test_link_account_encrypts_token_and_never_returns_it(env: Env) -> None:
    h = login(env)
    r = env.client.put(
        "/api/v1/settings/accounts/lichess",
        json={"username": "gus", "api_token": "lip_secret123", "auto_sync": True},
        headers=h,
    )
    assert r.status_code == 200
    assert r.json() == {
        "provider": "lichess",
        "username": "gus",
        "has_token": True,
        "auto_sync": True,
        "last_synced_at": None,
    }
    assert "lip_secret123" not in env.client.get("/api/v1/settings").text

    async def raw() -> str | None:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        async with async_sessionmaker(env.engine)() as s:
            return (await s.execute(select(LinkedAccount.api_token_enc))).scalar_one()

    stored = env.client.portal.call(raw)  # type: ignore[union-attr]
    assert stored and "lip_secret123" not in stored

    # Re-linking without a token keeps the stored one; an empty token removes it.
    r = env.client.put("/api/v1/settings/accounts/lichess", json={"username": "gus"}, headers=h)
    assert r.json()["has_token"] is True
    r = env.client.put(
        "/api/v1/settings/accounts/lichess", json={"username": "gus", "api_token": ""}, headers=h
    )
    assert r.json()["has_token"] is False


def test_link_validation_unlink_and_csrf(env: Env) -> None:
    h = login(env)
    url = "/api/v1/settings/accounts"
    assert env.client.put(f"{url}/myspace", json={"username": "gus"}, headers=h).status_code == 404
    assert env.client.put(f"{url}/lichess", json={"username": "x y!"}, headers=h).status_code == 422
    assert env.client.put(f"{url}/chesscom", json={"username": "hana"}).status_code == 403
    # Chess.com has no personal token in this app.
    r = env.client.put(f"{url}/chesscom", json={"username": "hana", "api_token": "t"}, headers=h)
    assert r.status_code == 422
    assert (
        env.client.put(f"{url}/chesscom", json={"username": "hana"}, headers=h).status_code == 200
    )
    assert env.client.delete(f"{url}/chesscom", headers=h).status_code == 204
    assert env.client.get("/api/v1/settings").json()["accounts"]["chesscom"] is None
    assert env.client.delete(f"{url}/chesscom", headers=h).status_code == 404


def test_lichess_sync_is_incremental_and_uses_the_token(env: Env) -> None:
    h = login(env)
    seen: list[httpx.Request] = []
    tokens: list[str | None] = []
    fake_lichess(env, seen, tokens)
    assert env.client.post("/api/v1/sync/lichess", headers=h).status_code == 409  # not linked
    env.client.put(
        "/api/v1/settings/accounts/lichess",
        json={"username": "gus", "api_token": "lip_tok"},
        headers=h,
    )
    before = datetime.now(UTC)
    r = env.client.post("/api/v1/sync/lichess", headers=h)
    assert r.status_code == 202
    s = state(env, r.json()["job_id"])
    assert s["status"] == "done" and s["imported"] == 3
    assert tokens[-1] == "lip_tok"
    assert "since" not in seen[-1].url.params  # first sync: everything recent
    acct = env.client.get("/api/v1/settings").json()["accounts"]["lichess"]
    synced = datetime.fromisoformat(acct["last_synced_at"])
    assert synced.replace(tzinfo=synced.tzinfo or UTC) >= before.replace(microsecond=0)

    s = state(env, env.client.post("/api/v1/sync/lichess", headers=h).json()["job_id"])
    assert s["imported"] == 0 and s["duplicates"] == 3
    since = int(seen[-1].url.params["since"])
    assert abs(since - int(synced.replace(tzinfo=synced.tzinfo or UTC).timestamp() * 1000)) < 5000


def test_chesscom_sync_only_reads_months_since_last_sync(env: Env) -> None:
    h = login(env)
    paths: list[str] = []
    fake_chesscom(env, paths)
    env.client.put("/api/v1/settings/accounts/chesscom", json={"username": "hana"}, headers=h)
    s = state(env, env.client.post("/api/v1/sync/chesscom", headers=h).json()["job_id"])
    assert s["status"] == "done" and int(s["imported"]) > 0  # type: ignore[call-overload]
    assert "/pub/player/hana/games/2026/11" in paths  # first sync walks back

    # Pretend the last sync was in December: November must not be fetched again.
    async def bump() -> None:
        from sqlalchemy.ext.asyncio import async_sessionmaker

        async with async_sessionmaker(env.engine)() as db:
            acct = (await db.execute(select(LinkedAccount))).scalar_one()
            acct.last_synced_at = datetime(2026, 12, 10, tzinfo=UTC)
            await db.commit()

    env.client.portal.call(bump)  # type: ignore[union-attr]
    paths.clear()
    s = state(env, env.client.post("/api/v1/sync/chesscom", headers=h).json()["job_id"])
    assert s["status"] == "done" and s["imported"] == 0
    assert "/pub/player/hana/games/2026/11" not in paths
    assert "/pub/player/hana/games/2026/12" in paths


def test_sync_auto_reviews_new_games_when_enabled(env: Env) -> None:
    h = login(env)
    fake_lichess(env, [], [])
    env.client.put("/api/v1/settings/accounts/lichess", json={"username": "gus"}, headers=h)
    env.client.put(
        "/api/v1/settings",
        json={"preferences": {"auto_review": "new", "default_preset": "quick"}},
        headers=h,
    )
    s = state(env, env.client.post("/api/v1/sync/lichess", headers=h).json()["job_id"])
    assert s["imported"] == 3 and s["reviews_queued"] == 3
    items = env.client.get("/api/v1/games").json()["items"]
    assert {g["review_status"] for g in items} == {"queued"}
    # Duplicates are not reviewed again.
    s = state(env, env.client.post("/api/v1/sync/lichess", headers=h).json()["job_id"])
    assert s["reviews_queued"] == 0


def test_sync_all_command_syncs_only_auto_sync_accounts(env: Env) -> None:
    h = login(env)
    fake_lichess(env, [], [])
    env.client.put(
        "/api/v1/settings/accounts/lichess",
        json={"username": "gus", "auto_sync": True},
        headers=h,
    )
    env.client.put(
        "/api/v1/settings/accounts/chesscom",
        json={"username": "hana", "auto_sync": False},
        headers=h,
    )
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.sync import sync_all

    app = env.client.app
    result = env.client.portal.call(  # type: ignore[union-attr]
        sync_all,
        async_sessionmaker(env.engine, expire_on_commit=False),
        app.state.lichess_factory,  # type: ignore[attr-defined]
        app.state.chesscom_factory,  # type: ignore[attr-defined]
        env.queue,
    )
    assert result == {"synced": 1, "failed": 0}
    assert len(env.client.get("/api/v1/games").json()["items"]) == 3
