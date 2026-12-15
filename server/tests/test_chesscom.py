import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.chesscom import (
    ChessComClient,
    ChessComError,
    Gone,
    NotFound,
    RateLimited,
    parse_game_url,
)

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "chesscom"
ARCHIVES = (FIX / "archives_hana.json").read_text()
DEC = (FIX / "month_2026_12.json").read_text()
NOV = (FIX / "month_2026_11.json").read_text()
BASE = "/pub/player/hana/games"


def routes(seen: list[httpx.Request] | None = None):  # type: ignore[no-untyped-def]
    table = {
        f"{BASE}/archives": ARCHIVES,
        f"{BASE}/2026/12": DEC,
        f"{BASE}/2026/11": NOV,
    }

    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(req)
        body = table.get(req.url.path)
        return (
            httpx.Response(200, text=body, headers={"ETag": '"v1"'})
            if body
            else httpx.Response(404)
        )

    return handler


def client(handler, *, sleeps=None, retries=2, cache=None):  # type: ignore[no-untyped-def]
    async def sleep(s: float) -> None:
        if sleeps is not None:
            sleeps.append(s)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return ChessComClient(
        http, contact="me@example.org", sleep=sleep, max_retries=retries, cache=cache
    )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.chess.com/game/live/123456789", "123456789"),
        ("https://www.chess.com/game/daily/987", "987"),
        ("https://www.chess.com/live/game/123456789", "123456789"),
        ("https://www.chess.com/analysis/game/live/123456789?tab=review", "123456789"),
        ("chess.com/game/live/55", "55"),
        ("https://www.chess.com/member/hana", None),
        ("https://lichess.org/aaaaaaaa", None),
        ("123456789", None),
        ("", None),
    ],
)
def test_parse_game_url(url: str, expected: str | None) -> None:
    assert parse_game_url(url) == expected


async def test_user_agent_names_the_app_and_a_contact() -> None:
    seen: list[httpx.Request] = []
    await client(routes(seen)).fetch_archives("hana")
    ua = seen[0].headers["user-agent"]
    assert "blunderbuss" in ua.lower() and "me@example.org" in ua


async def test_archives_are_listed_oldest_first() -> None:
    urls = await client(routes()).fetch_archives("hana")
    assert [u[-7:] for u in urls] == ["2026/11", "2026/12"]


async def test_recent_games_newest_first_and_stops_when_enough() -> None:
    seen: list[httpx.Request] = []
    games = await client(routes(seen)).fetch_recent("hana", count=2)
    assert [g.id for g in games] == ["1000000002", "1000000001"]
    paths = [r.url.path for r in seen]
    assert paths == [f"{BASE}/archives", f"{BASE}/2026/12"]  # November never fetched


async def test_recent_games_walks_back_across_months() -> None:
    games = await client(routes()).fetch_recent("hana", count=3)
    assert [g.id for g in games] == ["1000000002", "1000000001", "999999992"]
    assert (await client(routes()).fetch_recent("hana", count=50))[-1].id == "999999991"


async def test_filters_by_time_class_and_rated() -> None:
    games = await client(routes()).fetch_recent("hana", count=10, time_class="blitz")
    assert [g.id for g in games] == ["1000000002", "999999992"]


async def test_etag_makes_unchanged_months_free() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if req.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return routes()(req)

    cache: dict[str, tuple[str, str]] = {}
    a = await client(handler, cache=cache).fetch_recent("hana", count=2)
    b = await client(handler, cache=cache).fetch_recent("hana", count=2)
    assert [g.id for g in a] == [g.id for g in b]
    conditional = [r for r in seen if r.headers.get("if-none-match")]
    assert len(conditional) == 2  # archives list and December


async def test_find_game_scans_months_newest_first() -> None:
    seen: list[httpx.Request] = []
    g = await client(routes(seen)).find_game("hana", "999999992")
    assert g.id == "999999992" and "[Link" in g.pgn
    assert [r.url.path for r in seen][-2:] == [f"{BASE}/2026/12", f"{BASE}/2026/11"]


async def test_find_game_with_a_known_month_fetches_only_that_month() -> None:
    seen: list[httpx.Request] = []
    g = await client(routes(seen)).find_game("hana", "999999991", month="2026-11")
    assert g.id == "999999991"
    assert [r.url.path for r in seen] == [f"{BASE}/2026/11"]


async def test_find_game_not_found() -> None:
    with pytest.raises(NotFound, match="not found"):
        await client(routes()).find_game("hana", "424242")


async def test_404_410_429_are_distinct_errors() -> None:
    with pytest.raises(NotFound, match="user"):
        await client(lambda r: httpx.Response(404)).fetch_archives("ghost")
    with pytest.raises(Gone):
        await client(lambda r: httpx.Response(410)).fetch_archives("hana")
    with pytest.raises(ChessComError, match="500"):
        await client(lambda r: httpx.Response(500)).fetch_archives("hana")
    replies = [httpx.Response(429), httpx.Response(200, text=ARCHIVES)]
    sleeps: list[float] = []
    assert await client(lambda r: replies.pop(0), sleeps=sleeps).fetch_archives("hana")
    assert sleeps == [30]
    with pytest.raises(RateLimited):
        await client(lambda r: httpx.Response(429), sleeps=[], retries=1).fetch_archives("hana")


async def test_requests_are_serial() -> None:
    inflight = peak = 0

    async def handler(req: httpx.Request) -> httpx.Response:
        nonlocal inflight, peak
        inflight += 1
        peak = max(peak, inflight)
        await asyncio.sleep(0.01)
        inflight -= 1
        return httpx.Response(200, text=ARCHIVES)

    c = client(handler)
    await asyncio.gather(*(c.fetch_archives("hana") for _ in range(4)))
    assert peak == 1


async def test_malformed_month_body_is_an_error() -> None:
    with pytest.raises(ChessComError):
        await client(lambda r: httpx.Response(200, text="not json")).fetch_archives("hana")
    body = json.dumps({"games": [{"url": "x"}]})  # no pgn: skipped, not fatal
    h = lambda r: httpx.Response(200, text=ARCHIVES if "archives" in r.url.path else body)  # noqa: E731
    assert await client(h).fetch_recent("hana", count=5) == []
