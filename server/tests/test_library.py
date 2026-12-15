from tests.conftest import PASSWORD, Env
from tests.test_reviews_api import FOOLS, run_worker


def login(env: Env, email: str = "p@example.com") -> dict[str, str]:
    env.seed(email)
    r = env.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def pgn(
    white: str,
    black: str,
    date: str,
    result: str = "1-0",
    moves: str = "1. e4 e5 2. Nf3 Nc6",
    **tags: str,
) -> str:
    head = {"Event": "x", "Date": date, "White": white, "Black": black, "Result": result, **tags}
    return "".join(f'[{k} "{v}"]\n' for k, v in head.items()) + f"\n{moves} {result}\n\n"


LIBRARY = "".join(
    [
        pgn(
            "hana",
            "gus",
            "2026.12.01",
            "1-0",
            ECO="C20",
            Opening="King's Pawn Game",
            TimeControl="600+5",
        ),
        pgn(
            "ivy",
            "hana",
            "2026.12.05",
            "0-1",
            ECO="B20",
            Opening="Sicilian Defense",
            TimeControl="180+0",
        ),
        pgn(
            "kim",
            "lee",
            "2026.11.20",
            "1/2-1/2",
            ECO="D00",
            Opening="Queen's Pawn Game",
            TimeControl="600+5",
        ),
        pgn("hana", "lee", "????.??.??", "1-0", moves="1. d4 d5 2. c4 e6"),
    ]
)


def setup(env: Env) -> dict[str, str]:
    h = login(env)
    r = env.client.post("/api/v1/imports/pgn", data={"text": LIBRARY}, headers=h)
    assert len(r.json()["imported"]) == 4
    return h


def ids(env: Env, **params: object) -> list[str]:
    r = env.client.get("/api/v1/games", params=params)  # type: ignore[arg-type]
    assert r.status_code == 200, r.text
    return [f"{g['white']}-{g['black']}" for g in r.json()["items"]]


def test_default_order_is_newest_first_with_undated_last(env: Env) -> None:
    setup(env)
    assert ids(env) == ["ivy-hana", "hana-gus", "kim-lee", "hana-lee"]
    assert ids(env, sort="date") == ["kim-lee", "hana-gus", "ivy-hana", "hana-lee"]


def test_filters_source_result_time_control_and_eco(env: Env) -> None:
    setup(env)
    assert ids(env, source="pgn") == ["ivy-hana", "hana-gus", "kim-lee", "hana-lee"]
    assert ids(env, source="lichess") == []
    assert ids(env, result="1/2-1/2") == ["kim-lee"]
    assert ids(env, time_control="600+5") == ["hana-gus", "kim-lee"]
    assert ids(env, eco="C") == ["hana-gus"]  # ECO prefix


def test_opponent_opening_search_and_player_colour(env: Env) -> None:
    setup(env)
    assert ids(env, player="hana", opponent="LEE") == ["hana-lee"]
    assert ids(env, player="hana", color="white") == ["hana-gus", "hana-lee"]
    assert ids(env, player="hana", color="black") == ["ivy-hana"]
    assert ids(env, opening="sicil") == ["ivy-hana"]
    assert ids(env, q="gus") == ["hana-gus"]  # search matches opponent names...
    assert ids(env, q="queen's") == ["kim-lee"]  # ...and opening names
    assert env.client.get("/api/v1/games", params={"color": "white"}).status_code == 422


def test_date_range(env: Env) -> None:
    setup(env)
    assert ids(env, date_from="2026-12-01") == ["ivy-hana", "hana-gus"]
    assert ids(env, date_to="2026-11-30") == ["kim-lee"]
    assert ids(env, date_from="2026-11-25", date_to="2026-12-03") == ["hana-gus"]


def test_paging(env: Env) -> None:
    setup(env)
    r = env.client.get("/api/v1/games", params={"page_size": 3, "page": 2}).json()
    assert (r["total"], r["page"], r["page_size"]) == (4, 2, 3)
    assert [g["white"] for g in r["items"]] == ["hana"]
    assert env.client.get("/api/v1/games", params={"page_size": 500}).status_code == 422


def test_tags_notes_collection_via_patch_and_tag_filter(env: Env) -> None:
    h = setup(env)
    gid = env.client.get("/api/v1/games", params={"q": "gus"}).json()["items"][0]["id"]
    r = env.client.patch(
        f"/api/v1/games/{gid}",
        json={
            "tags": [" Club ", "club", "Endgame"],
            "note": "Missed a draw",
            "collection": "League 2027",
        },
        headers=h,
    )
    assert r.status_code == 200
    g = r.json()
    assert g["tags"] == ["club", "endgame"] and g["note"] == "Missed a draw"
    assert g["collection"] == "League 2027"
    assert ids(env, tag="club") == ["hana-gus"]
    assert ids(env, collection="League 2027") == ["hana-gus"]
    # partial update leaves the rest alone
    env.client.patch(f"/api/v1/games/{gid}", json={"note": ""}, headers=h)
    g = env.client.get(f"/api/v1/games/{gid}").json()
    assert g["tags"] == ["club", "endgame"] and g["note"] == ""


def test_patch_validation_csrf_and_ownership(env: Env) -> None:
    h = setup(env)
    gid = env.client.get("/api/v1/games").json()["items"][0]["id"]
    assert env.client.patch(f"/api/v1/games/{gid}", json={"note": "x"}).status_code == 403
    assert (
        env.client.patch(f"/api/v1/games/{gid}", json={"tags": ["x"] * 25}, headers=h).status_code
        == 422
    )
    assert (
        env.client.patch(f"/api/v1/games/{gid}", json={"tags": ["y" * 40]}, headers=h).status_code
        == 422
    )
    assert env.client.patch("/api/v1/games/9999", json={"note": "x"}, headers=h).status_code == 404
    env.client.post("/api/v1/auth/logout", headers=h)
    hb = login(env, "b@example.com")
    assert (
        env.client.patch(f"/api/v1/games/{gid}", json={"note": "x"}, headers=hb).status_code == 404
    )
    assert env.client.delete(f"/api/v1/games/{gid}", headers=hb).status_code == 404


def test_delete_removes_the_game_and_its_reviews(env: Env) -> None:
    h = login(env)
    gid = env.client.post("/api/v1/imports/pgn", data={"text": FOOLS}, headers=h).json()[
        "imported"
    ][0]
    started = env.client.post(f"/api/v1/games/{gid}/reviews", json={}, headers=h).json()
    run_worker(env)
    assert env.client.delete(f"/api/v1/games/{gid}", headers=h).status_code == 204
    assert env.client.get(f"/api/v1/games/{gid}").status_code == 404
    assert env.client.get(f"/api/v1/reviews/{started['review_id']}").status_code == 404
    assert ids(env) == []
    # and it can be imported again
    assert (
        len(
            env.client.post("/api/v1/imports/pgn", data={"text": FOOLS}, headers=h).json()[
                "imported"
            ]
        )
        == 1
    )


def test_review_columns_and_has_blunders_filter(env: Env) -> None:
    h = login(env)
    fools = env.client.post("/api/v1/imports/pgn", data={"text": FOOLS}, headers=h).json()[
        "imported"
    ][0]
    env.client.post("/api/v1/imports/pgn", data={"text": pgn("a", "b", "2026.01.01")}, headers=h)
    env.client.post(f"/api/v1/games/{fools}/reviews", json={}, headers=h)
    items = {g["id"]: g for g in env.client.get("/api/v1/games").json()["items"]}
    assert items[fools]["review_status"] == "queued" and items[fools]["blunders"] is None
    run_worker(env)
    items = {g["id"]: g for g in env.client.get("/api/v1/games").json()["items"]}
    g = items[fools]
    assert g["review_status"] == "done" and g["blunders"] == 1
    assert g["accuracy_white"] is not None and g["accuracy_black"] is not None
    others = [x for x in items.values() if x["id"] != fools]
    assert others[0]["review_status"] is None
    only = env.client.get("/api/v1/games", params={"has_blunders": "true"}).json()["items"]
    assert [x["id"] for x in only] == [fools]
    none = env.client.get("/api/v1/games", params={"has_blunders": "false"}).json()["items"]
    assert fools not in [x["id"] for x in none] and len(none) == 1
    assert [
        x["id"]
        for x in env.client.get("/api/v1/games", params={"reviewed": "true"}).json()["items"]
    ] == [fools]
