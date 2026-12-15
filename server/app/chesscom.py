"""Chess.com Published-Data API adapter. Serial requests, ETag caching, explicit errors.

The PubAPI has no single-game endpoint, so a game URL import scans the player's monthly
archives (newest first) for that game id; the month can be given to skip the scan.
"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import httpx

from .provider import ProviderError

BASE = "https://api.chess.com"
MAX_GAMES = 200
BACKOFF_S = 30
MAX_SCAN_MONTHS = 24

_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?chess\.com/"
    r"(?:analysis/)?(?:game/(?:live/|daily/)|(?:live|daily)/game/)(\d+)(?:[/?#].*)?$"
)
_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


class ChessComError(ProviderError):
    pass


class NotFound(ChessComError):
    pass


class Gone(ChessComError):
    pass


class RateLimited(ChessComError):
    pass


@dataclass(frozen=True)
class ChessComGame:
    id: str
    pgn: str
    time_class: str | None
    rated: bool | None


def parse_game_url(text: str) -> str | None:
    m = _URL.match(text.strip())
    return m.group(1) if m else None


def _game_id(url: str) -> str | None:
    m = re.search(r"/(\d+)/?$", url)
    return m.group(1) if m else None


class ChessComClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        contact: str | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_retries: int = 3,
        cache: dict[str, tuple[str, str]] | None = None,
    ) -> None:
        self.http = http
        who = f"; contact: {contact}" if contact else ""
        self.user_agent = f"Blunderbuss/0.1 (self-hosted chess review{who})"
        self.sleep = sleep
        self.max_retries = max_retries
        self.cache: dict[str, tuple[str, str]] = cache if cache is not None else {}
        self._lock = asyncio.Lock()  # one request at a time

    async def _get(self, path: str) -> str:
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        cached = self.cache.get(path)
        if cached:
            headers["If-None-Match"] = cached[0]
        async with self._lock:
            for attempt in range(self.max_retries + 1):
                resp = await self.http.get(BASE + path, headers=headers)
                status = resp.status_code
                if status == 429:
                    if attempt == self.max_retries:
                        raise RateLimited("Chess.com is rate limiting requests; try again later")
                    await self.sleep(BACKOFF_S * (attempt + 1))
                    continue
                if status == 304 and cached:
                    return cached[1]
                if status == 404:
                    raise NotFound("Chess.com user not found")
                if status == 410:
                    raise Gone("Chess.com no longer serves that data")
                if status >= 400:
                    raise ChessComError(f"Chess.com returned HTTP {status}")
                etag = resp.headers.get("ETag")
                if etag:
                    self.cache[path] = (etag, resp.text)
                return resp.text
        raise ChessComError("unreachable")  # pragma: no cover

    async def _json(self, path: str) -> dict[str, object]:
        try:
            data = json.loads(await self._get(path))
        except json.JSONDecodeError:
            raise ChessComError("Chess.com sent an unreadable response") from None
        if not isinstance(data, dict):
            raise ChessComError("Chess.com sent an unexpected response")
        return data

    async def fetch_archives(self, username: str) -> list[str]:
        """Month archive URLs, oldest first."""
        data = await self._json(f"/pub/player/{username.lower()}/games/archives")
        archives = data.get("archives", [])
        if not isinstance(archives, list):
            raise ChessComError("Chess.com sent an unexpected response")
        return [str(a) for a in archives]

    async def _month(self, username: str, year: str, month: str) -> list[ChessComGame]:
        data = await self._json(f"/pub/player/{username.lower()}/games/{year}/{month}")
        raw = data.get("games", [])
        games = []
        for g in raw if isinstance(raw, list) else []:
            if not isinstance(g, dict) or not g.get("pgn") or not g.get("url"):
                continue
            gid = _game_id(str(g["url"]))
            if gid:
                rated = g.get("rated")
                games.append(
                    ChessComGame(
                        gid,
                        str(g["pgn"]),
                        str(g["time_class"]) if g.get("time_class") else None,
                        rated if isinstance(rated, bool) else None,
                    )
                )
        return games

    async def fetch_recent(
        self,
        username: str,
        count: int = 20,
        time_class: str | None = None,
        rated: bool | None = None,
    ) -> list[ChessComGame]:
        """Newest games first, walking back month by month until `count` are found."""
        count = min(max(count, 1), MAX_GAMES)
        out: list[ChessComGame] = []
        for url in reversed(await self.fetch_archives(username)):
            year, month = url.rstrip("/").split("/")[-2:]
            for g in reversed(await self._month(username, year, month)):
                if time_class and g.time_class != time_class:
                    continue
                if rated is not None and g.rated != rated:
                    continue
                out.append(g)
                if len(out) >= count:
                    return out
        return out

    async def fetch_since(self, username: str, since: datetime) -> list[ChessComGame]:
        """Every game in the month of `since` and later months (re-reading a month is cheap:
        unchanged months answer 304). Duplicates are dropped by the importer."""
        wanted = (since.year, since.month)
        out: list[ChessComGame] = []
        for url in await self.fetch_archives(username):
            year, month = url.rstrip("/").split("/")[-2:]
            if (int(year), int(month)) >= wanted:
                out += await self._month(username, year, month)
        return out

    async def find_game(
        self, username: str, game_id: str, month: str | None = None
    ) -> ChessComGame:
        if month:
            m = _MONTH.match(month)
            if not m:
                raise ChessComError("month must look like 2026-11")
            months = [(m.group(1), m.group(2))]
        else:
            tail = list(reversed(await self.fetch_archives(username)))[:MAX_SCAN_MONTHS]
            months = [tuple(u.rstrip("/").split("/")[-2:]) for u in tail]  # type: ignore[misc]
        for year, mm in months:
            for g in await self._month(username, year, mm):
                if g.id == game_id:
                    return g
        raise NotFound("Game not found in that player's recent archives")
