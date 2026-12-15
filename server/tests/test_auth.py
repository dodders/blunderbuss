from datetime import timedelta

from tests.conftest import PASSWORD, Env


def login(env: Env, email: str = "owner@example.com", password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return env.client.post("/api/v1/auth/login", json={"email": email, "password": password})


def csrf(env: Env) -> dict[str, str]:
    return {"X-CSRF-Token": env.client.get("/api/v1/me").json()["csrf_token"]}


def test_me_requires_login(env: Env) -> None:
    assert env.client.get("/api/v1/me").status_code == 401


def test_login_sets_httponly_samesite_lax_cookie_and_me_works(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    r = login(env)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = env.client.get("/api/v1/me").json()
    assert me["email"] == "owner@example.com" and me["role"] == "owner"
    assert "password" not in str(me)


def test_cookie_is_secure_by_default() -> None:
    from app.config import Settings

    assert Settings().cookie_secure is True


def test_wrong_password_and_unknown_email_look_the_same(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    a = login(env, password="wrong password!!")
    b = login(env, email="nobody@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_logout_needs_csrf_and_ends_session(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    login(env)
    assert env.client.post("/api/v1/auth/logout").status_code == 403
    assert env.client.post("/api/v1/auth/logout", headers=csrf(env)).status_code == 204
    assert env.client.get("/api/v1/me").status_code == 401


def test_expired_session_is_rejected(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    login(env)
    from sqlalchemy import update

    from app.models import Session

    async def expire() -> None:
        from datetime import UTC, datetime

        from sqlalchemy.ext.asyncio import async_sessionmaker

        async with async_sessionmaker(env.engine)() as s:
            await s.execute(update(Session).values(expires_at=datetime.now(UTC) - timedelta(1)))
            await s.commit()

    env.client.portal.call(expire)  # type: ignore[union-attr]
    assert env.client.get("/api/v1/me").status_code == 401


def test_login_is_rate_limited(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    codes = [login(env, password="wrong password!!").status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    assert login(env).status_code == 429  # even the right password, while locked out


def test_only_owner_can_create_invites(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    env.seed("p@example.com", "player")
    assert env.client.post("/api/v1/invites").status_code in (401, 403)
    login(env, "p@example.com")
    assert env.client.post("/api/v1/invites", headers=csrf(env)).status_code == 403
    login(env)
    assert env.client.post("/api/v1/invites").status_code == 403  # no CSRF header
    r = env.client.post("/api/v1/invites", headers=csrf(env))
    assert r.status_code == 201 and len(r.json()["token"]) >= 32


def invite(env: Env) -> str:
    env.seed("owner@example.com", "owner")
    login(env)
    token: str = env.client.post("/api/v1/invites", headers=csrf(env)).json()["token"]
    env.client.cookies.clear()
    return token


def register(env: Env, token: str, email: str = "new@example.com", password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return env.client.post(
        "/api/v1/auth/register", json={"token": token, "email": email, "password": password}
    )


def test_register_with_invite_creates_player_and_logs_in(env: Env) -> None:
    r = register(env, invite(env))
    assert r.status_code == 201
    me = env.client.get("/api/v1/me").json()
    assert me["email"] == "new@example.com" and me["role"] == "player"


def test_invite_is_single_use(env: Env) -> None:
    token = invite(env)
    assert register(env, token).status_code == 201
    env.client.cookies.clear()
    assert register(env, token, email="other@example.com").status_code == 400


def test_invalid_or_expired_invite_rejected(env: Env) -> None:
    assert register(env, "nope").status_code == 400
    token = invite(env)
    from sqlalchemy import update
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models import Invite

    async def expire() -> None:
        from datetime import UTC, datetime

        async with async_sessionmaker(env.engine)() as s:
            await s.execute(update(Invite).values(expires_at=datetime.now(UTC) - timedelta(1)))
            await s.commit()

    env.client.portal.call(expire)  # type: ignore[union-attr]
    assert register(env, token).status_code == 400


def test_register_rejects_weak_password_and_duplicate_email(env: Env) -> None:
    token = invite(env)
    assert register(env, token, password="short").status_code == 422
    assert register(env, token, email="owner@example.com").status_code == 400
    # the failed attempts did not burn the invite
    assert register(env, token).status_code == 201


def test_passwords_are_hashed_with_argon2id(env: Env) -> None:
    env.seed("owner@example.com", "owner")
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models import User

    async def get() -> str:
        async with async_sessionmaker(env.engine)() as s:
            return (await s.execute(select(User.password_hash))).scalar_one()

    h: str = env.client.portal.call(get)  # type: ignore[union-attr]
    assert h.startswith("$argon2id$") and PASSWORD not in h


def test_cors_allows_pages_origin_with_credentials(env: Env) -> None:
    r = env.client.get("/api/v1/me", headers={"Origin": "https://chess.dodders.org"})
    assert r.headers["access-control-allow-origin"] == "https://chess.dodders.org"
    assert r.headers["access-control-allow-credentials"] == "true"
    r = env.client.get("/api/v1/me", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
