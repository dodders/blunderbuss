from pathlib import Path

from tests.conftest import PASSWORD, Env

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "pgn"


def pgn(name: str) -> str:
    return (FIXTURES / name).read_text()


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def paste(env: Env, headers: dict[str, str], text: str):  # type: ignore[no-untyped-def]
    return env.client.post("/api/v1/imports/pgn", data={"text": text}, headers=headers)


def test_requires_login_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/pgn", data={"text": "1. e4 *"}).status_code == 401
    login(env)
    assert env.client.post("/api/v1/imports/pgn", data={"text": "1. e4 *"}).status_code == 403


def test_paste_returns_the_game_and_stores_nothing(env: Env) -> None:
    h = login(env)
    r = paste(env, h, pgn("single.pgn"))
    assert r.status_code == 200
    (game,) = r.json()["games"]
    assert (game["white"], game["black"]) == ("Alice", "Bob")
    assert "1. e4 e5" in game["pgn"]
    assert env.client.get("/api/v1/games").status_code == 404  # no library any more


def test_file_upload_multi_game_lists_every_game(env: Env) -> None:
    h = login(env)
    r = env.client.post(
        "/api/v1/imports/pgn",
        files={"file": ("games.pgn", pgn("multi.pgn").encode(), "application/x-chess-pgn")},
        headers=h,
    )
    assert r.status_code == 200 and len(r.json()["games"]) == 3


def test_bad_game_is_reported_and_good_game_listed(env: Env) -> None:
    h = login(env)
    body = paste(env, h, pgn("one_bad.pgn")).json()
    assert len(body["games"]) == 1
    (err,) = body["errors"]
    assert (err["game_number"], err["line"], err["move"]) == (2, 9, "Nf3")


def test_nothing_readable_is_a_400(env: Env) -> None:
    h = login(env)
    assert paste(env, h, "   ").status_code == 400
    r = paste(env, h, "not a pgn at all")
    assert r.status_code == 400 and r.json()["detail"]["errors"]


def test_limits_return_413(env: Env) -> None:
    h = login(env)
    many = "\n\n".join(f'[White "p{i}"]\n\n1. e4 *' for i in range(201))
    assert paste(env, h, many).status_code == 413
    big = env.client.post(
        "/api/v1/imports/pgn",
        files={"file": ("big.pgn", b"x" * (5 * 1024 * 1024 + 1))},
        headers=h,
    )
    assert big.status_code == 413
