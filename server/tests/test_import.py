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


def test_import_requires_login_and_csrf(env: Env) -> None:
    assert env.client.post("/api/v1/imports/pgn", data={"text": "1. e4 *"}).status_code == 401
    login(env)
    assert env.client.post("/api/v1/imports/pgn", data={"text": "1. e4 *"}).status_code == 403


def test_paste_creates_game_and_it_is_in_the_library(env: Env) -> None:
    h = login(env)
    r = paste(env, h, pgn("single.pgn"))
    assert r.status_code == 201
    body = r.json()
    assert len(body["imported"]) == 1 and body["duplicates"] == 0 and body["errors"] == []
    assert body["summary"] == "1 imported"
    gid = body["imported"][0]
    game = env.client.get(f"/api/v1/games/{gid}").json()
    assert (game["white"], game["black"], game["source"]) == ("Alice", "Bob", "pgn")
    assert "1. e4 e5" in game["pgn"]
    listing = env.client.get("/api/v1/games").json()
    assert [g["id"] for g in listing["items"]] == [gid]
    assert "pgn" not in listing["items"][0]


def test_file_upload_multi_game(env: Env) -> None:
    h = login(env)
    r = env.client.post(
        "/api/v1/imports/pgn",
        files={"file": ("games.pgn", pgn("multi.pgn").encode(), "application/x-chess-pgn")},
        headers=h,
    )
    assert r.status_code == 201 and len(r.json()["imported"]) == 3


def test_reimport_is_deduplicated_and_reported(env: Env) -> None:
    h = login(env)
    paste(env, h, pgn("multi.pgn"))
    r = paste(env, h, pgn("multi.pgn") + "\n\n" + pgn("single.pgn")).json()
    assert len(r["imported"]) == 1 and r["duplicates"] == 3
    assert r["summary"] == "1 imported, 3 already in your library"
    assert len(env.client.get("/api/v1/games").json()["items"]) == 4


def test_duplicate_within_one_upload_is_skipped(env: Env) -> None:
    h = login(env)
    r = paste(env, h, pgn("single.pgn") + "\n\n" + pgn("single.pgn")).json()
    assert len(r["imported"]) == 1 and r["duplicates"] == 1


def test_bad_game_is_reported_and_good_game_imported(env: Env) -> None:
    h = login(env)
    r = paste(env, h, pgn("one_bad.pgn"))
    assert r.status_code == 201
    body = r.json()
    assert len(body["imported"]) == 1
    (err,) = body["errors"]
    assert (err["game_number"], err["line"], err["move"]) == (2, 9, "Nf3")
    assert body["summary"] == "1 imported, 1 failed"


def test_nothing_importable_is_a_400(env: Env) -> None:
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


def test_libraries_are_private_and_dedupe_is_per_user(env: Env) -> None:
    ha = login(env, "a@example.com")
    gid = paste(env, ha, pgn("single.pgn")).json()["imported"][0]
    env.client.post("/api/v1/auth/logout", headers=ha)
    hb = login(env, "b@example.com")
    assert env.client.get(f"/api/v1/games/{gid}").status_code == 404
    assert env.client.get("/api/v1/games").json()["items"] == []
    assert len(paste(env, hb, pgn("single.pgn")).json()["imported"]) == 1  # not a duplicate for b
