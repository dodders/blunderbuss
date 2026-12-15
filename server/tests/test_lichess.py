import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.lichess import (
    GameNotFound,
    LichessClient,
    LichessError,
    RateLimited,
    parse_game_ref,
)

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "lichess"
GAME = (FIX / "game_aaaaaaaa.pgn").read_text()
NDJSON = (FIX / "user_gus.ndjson").read_text()


def client(handler, *, token=None, sleeps=None, retries=2):  # type: ignore[no-untyped-def]
    async def sleep(s: float) -> None:
        if sleeps is not None:
            sleeps.append(s)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return LichessClient(http, token=token, sleep=sleep, max_retries=retries)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://lichess.org/AbCdEfGh", "AbCdEfGh"),
        ("lichess.org/AbCdEfGh", "AbCdEfGh"),
        ("https://lichess.org/AbCdEfGh/black", "AbCdEfGh"),
        ("https://lichess.org/AbCdEfGhIjKl", "AbCdEfGh"),  # 12-char id: game + player
        ("https://lichess.org/AbCdEfGh#12", "AbCdEfGh"),
        ("AbCdEfGh", "AbCdEfGh"),
        (" AbCdEfGh ", "AbCdEfGh"),
        ("https://lichess.org/study/abcd", None),
        ("https://example.com/AbCdEfGh", None),
        ("short", None),
        ("", None),
    ],
)
def test_parse_game_ref(text: str, expected: str | None) -> None:
    assert parse_game_ref(text) == expected


async def test_fetch_game_uses_the_single_game_export_with_clocks_and_evals() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text=GAME)

    pgn = await client(handler).fetch_game("aaaaaaaa")
    assert pgn == GAME
    (req,) = seen
    assert req.url.host == "lichess.org" and req.url.path == "/game/export/aaaaaaaa"
    assert req.url.params["clocks"] == "true" and req.url.params["evals"] == "true"
    assert "application/x-chess-pgn" in req.headers["accept"]
    assert "user-agent" in req.headers and "blunderbuss" in req.headers["user-agent"].lower()
    assert "authorization" not in req.headers


async def test_token_is_sent_as_a_bearer_header() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"] == "Bearer lip_secret"
        return httpx.Response(200, text=GAME)

    await client(handler, token="lip_secret").fetch_game("aaaaaaaa")


async def test_fetch_user_games_parses_ndjson_and_passes_filters() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text=NDJSON)

    games = await client(handler).fetch_user_games(
        "gus", max_games=20, since_ms=1000, until_ms=2000, perf_type="blitz", rated=True
    )
    assert [g.id for g in games] == ["aaaaaaaa", "bbbbbbbb", "cccccccc"]
    assert games[0].pgn.startswith("[Event")
    p = seen[0].url.params
    assert seen[0].url.path == "/api/games/user/gus"
    assert (p["max"], p["since"], p["until"], p["perfType"], p["rated"]) == (
        "20",
        "1000",
        "2000",
        "blitz",
        "true",
    )
    assert p["pgnInBody"] == "true" and p["clocks"] == "true" and p["evals"] == "true"
    assert "application/x-ndjson" in seen[0].headers["accept"]


async def test_max_games_is_capped_at_200() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.params["max"] == "200"
        return httpx.Response(200, text="")

    assert await client(handler).fetch_user_games("gus", max_games=5000) == []


async def test_404_is_a_clear_error() -> None:
    with pytest.raises(GameNotFound):
        await client(lambda r: httpx.Response(404)).fetch_game("zzzzzzzz")
    with pytest.raises(GameNotFound):
        await client(lambda r: httpx.Response(404)).fetch_user_games("nobody")


async def test_429_backs_off_then_retries() -> None:
    replies = [httpx.Response(429), httpx.Response(429), httpx.Response(200, text=GAME)]
    sleeps: list[float] = []
    pgn = await client(lambda r: replies.pop(0), sleeps=sleeps).fetch_game("aaaaaaaa")
    assert pgn == GAME
    assert sleeps == [60, 120]  # Lichess asks for a minute; back off further each time


async def test_429_forever_gives_up() -> None:
    with pytest.raises(RateLimited):
        await client(lambda r: httpx.Response(429), sleeps=[], retries=2).fetch_game("aaaaaaaa")


async def test_other_errors_raise_lichess_error() -> None:
    with pytest.raises(LichessError, match="500"):
        await client(lambda r: httpx.Response(500)).fetch_game("aaaaaaaa")


async def test_requests_are_made_one_at_a_time() -> None:
    inflight = peak = 0

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal inflight, peak
        inflight += 1
        peak = max(peak, inflight)
        await asyncio.sleep(0.01)
        inflight -= 1
        return httpx.Response(200, text=GAME)

    c = client(handler)
    await asyncio.gather(*(c.fetch_game("aaaaaaaa") for _ in range(4)))
    assert peak == 1


def test_bad_ndjson_line_is_skipped_not_fatal() -> None:
    from app.lichess import parse_ndjson

    text = (
        json.dumps({"id": "aaaaaaaa", "pgn": "1. e4 *"}) + "\nnot json\n" + json.dumps({"id": "x"})
    )
    assert [g.id for g in parse_ndjson(text)] == ["aaaaaaaa"]  # line 3 has no pgn
