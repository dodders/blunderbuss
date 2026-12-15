from tests.conftest import PASSWORD, Env
from tests.test_reviews_api import FOOLS, run_worker


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def reviewed_game(env: Env, h: dict[str, str], pgn: str = FOOLS) -> int:
    gid: int = env.client.post("/api/v1/imports/pgn", data={"text": pgn}, headers=h).json()[
        "imported"
    ][0]
    env.client.post(f"/api/v1/games/{gid}/reviews", json={}, headers=h)
    run_worker(env)
    return gid


def test_share_link_gives_anonymous_read_only_access(env: Env) -> None:
    h = login(env)
    gid = reviewed_game(env, h)
    env.client.patch(
        f"/api/v1/games/{gid}", json={"note": "private!", "tags": ["secret"]}, headers=h
    )
    r = env.client.post(f"/api/v1/games/{gid}/share", headers=h)
    assert r.status_code == 201
    token = r.json()["token"]
    assert len(token) >= 32 and r.json()["path"] == f"/shared/{token}"

    env.client.cookies.clear()  # an anonymous viewer
    s = env.client.get(f"/api/v1/shared/{token}")
    assert s.status_code == 200
    body = s.json()
    assert body["review"]["status"] == "done"
    assert [m["san"] for m in body["review"]["moves"]] == ["f3", "e5", "g4", "Qh4#"]
    assert "1. f3 e5" in body["game"]["pgn"]
    text = s.text
    assert "private!" not in text and "secret" not in text and "p@example.com" not in text
    assert s.headers["cache-control"] == "no-store"
    # read-only: nothing to write with
    assert env.client.post(f"/api/v1/shared/{token}").status_code == 405


def test_creating_a_link_twice_returns_the_same_one(env: Env) -> None:
    h = login(env)
    gid = reviewed_game(env, h)
    a = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    b = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    assert a == b


def test_revoking_stops_access_and_a_new_link_is_different(env: Env) -> None:
    h = login(env)
    gid = reviewed_game(env, h)
    token = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    assert env.client.delete(f"/api/v1/games/{gid}/share", headers=h).status_code == 204
    assert env.client.get(f"/api/v1/shared/{token}").status_code == 404
    new = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    assert new != token
    assert env.client.get(f"/api/v1/shared/{new}").status_code == 200


def test_cannot_share_without_a_finished_review_or_someone_elses_game(env: Env) -> None:
    h = login(env, "a@example.com")
    gid = env.client.post("/api/v1/imports/pgn", data={"text": FOOLS}, headers=h).json()[
        "imported"
    ][0]
    assert env.client.post(f"/api/v1/games/{gid}/share", headers=h).status_code == 409
    assert env.client.post(f"/api/v1/games/{gid}/share").status_code == 403  # no CSRF token
    reviewed = reviewed_game(env, h, "1. e4 e5 2. Nf3 Nc6 *")
    env.client.post("/api/v1/auth/logout", headers=h)
    hb = login(env, "b@example.com")
    assert env.client.post(f"/api/v1/games/{reviewed}/share", headers=hb).status_code == 404
    assert env.client.delete(f"/api/v1/games/{reviewed}/share", headers=hb).status_code == 404


def test_unknown_token_and_deleted_game_are_404(env: Env) -> None:
    h = login(env)
    assert env.client.get("/api/v1/shared/nope").status_code == 404
    gid = reviewed_game(env, h)
    token = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    env.client.delete(f"/api/v1/games/{gid}", headers=h)
    assert env.client.get(f"/api/v1/shared/{token}").status_code == 404


def test_share_uses_the_latest_finished_review(env: Env) -> None:
    h = login(env)
    gid = reviewed_game(env, h)
    first = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    env.client.post(f"/api/v1/games/{gid}/reviews", json={"preset": "quick"}, headers=h)
    run_worker(env)
    second = env.client.post(f"/api/v1/games/{gid}/share", headers=h).json()["token"]
    assert second != first  # a new review gets its own link
    assert env.client.get(f"/api/v1/shared/{second}").json()["review"]["preset"] == "quick"


def test_move_notes_are_per_user_and_empty_text_deletes(env: Env) -> None:
    h = login(env)
    gid = env.client.post("/api/v1/imports/pgn", data={"text": FOOLS}, headers=h).json()[
        "imported"
    ][0]
    assert (
        env.client.put(
            f"/api/v1/games/{gid}/notes/3", json={"text": "Why g4??"}, headers=h
        ).status_code
        == 200
    )
    env.client.put(f"/api/v1/games/{gid}/notes/1", json={"text": "fine"}, headers=h)
    assert env.client.get(f"/api/v1/games/{gid}/notes").json() == {"1": "fine", "3": "Why g4??"}
    env.client.put(f"/api/v1/games/{gid}/notes/1", json={"text": "  "}, headers=h)
    assert env.client.get(f"/api/v1/games/{gid}/notes").json() == {"3": "Why g4??"}
    assert (
        env.client.put(f"/api/v1/games/{gid}/notes/99", json={"text": "x"}, headers=h).status_code
        == 422
    )
    assert (
        env.client.put(f"/api/v1/games/{gid}/notes/0", json={"text": "x"}, headers=h).status_code
        == 422
    )
    assert (
        env.client.put(
            f"/api/v1/games/{gid}/notes/2", json={"text": "x" * 3000}, headers=h
        ).status_code
        == 422
    )
    assert env.client.put(f"/api/v1/games/{gid}/notes/2", json={"text": "x"}).status_code == 403
    env.client.post("/api/v1/auth/logout", headers=h)
    login(env, "b@example.com")
    assert env.client.get(f"/api/v1/games/{gid}/notes").status_code == 404


def bulk(env: Env, h: dict[str, str], **body: object):  # type: ignore[no-untyped-def]
    return env.client.post("/api/v1/games/bulk", json=body, headers=h)


def three_games(env: Env, h: dict[str, str]) -> list[int]:
    ids = []
    for w in ("a", "b", "c"):
        pgn = f'[White "{w}"]\n[Black "z"]\n[Date "2026.01.01"]\n\n1. e4 e5 *\n'
        ids.append(
            env.client.post("/api/v1/imports/pgn", data={"text": pgn}, headers=h).json()[
                "imported"
            ][0]
        )
    return ids


def test_bulk_tag_untag_and_delete(env: Env) -> None:
    h = login(env)
    a, b, c = three_games(env, h)
    assert bulk(env, h, ids=[a, b], action="tag", tag="Review Me").json() == {
        "affected": 2,
        "skipped": 0,
    }
    tags = {g["id"]: g["tags"] for g in env.client.get("/api/v1/games").json()["items"]}
    assert tags[a] == tags[b] == ["review me"] and tags[c] == []
    assert bulk(env, h, ids=[a], action="untag", tag="review me").json()["affected"] == 1
    assert bulk(env, h, ids=[a, b, 9999], action="delete").json() == {"affected": 2, "skipped": 1}
    assert [g["id"] for g in env.client.get("/api/v1/games").json()["items"]] == [c]


def test_bulk_review_queues_a_job_per_game(env: Env) -> None:
    h = login(env)
    ids = three_games(env, h)
    r = bulk(env, h, ids=ids, action="review", preset="quick").json()
    assert r["affected"] == 3 and len(r["job_ids"]) == 3
    for gid in ids:
        assert env.client.get(f"/api/v1/games/{gid}").json()["review_status"] == "queued"


def test_bulk_ignores_other_users_games_and_validates(env: Env) -> None:
    ha = login(env, "a@example.com")
    (mine, *_) = three_games(env, ha)
    env.client.post("/api/v1/auth/logout", headers=ha)
    hb = login(env, "b@example.com")
    assert bulk(env, hb, ids=[mine], action="delete").json() == {"affected": 0, "skipped": 1}
    assert bulk(env, hb, ids=[], action="delete").status_code == 422
    assert bulk(env, hb, ids=list(range(201)), action="delete").status_code == 422
    assert bulk(env, hb, ids=[1], action="tag").status_code == 422  # tag needs a tag
    assert bulk(env, hb, ids=[1], action="explode").status_code == 422
    assert (
        env.client.post("/api/v1/games/bulk", json={"ids": [1], "action": "delete"}).status_code
        == 403
    )
