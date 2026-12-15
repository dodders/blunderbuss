"""Lichess import adapter. Network only through an injected httpx client; serial requests.

Endpoint names follow the Lichess API docs (single-game export and user games export);
the PRD lists confirming them against the live OpenAPI spec as an open item.
"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from .provider import ProviderError

BASE = "https://lichess.org"
USER_AGENT = "Blunderbuss/0.1 (self-hosted chess review)"
MAX_GAMES = 200
BACKOFF_S = 60

_REF = re.compile(
    r"^(?:https?://)?(?:www\.)?lichess\.org/([A-Za-z0-9]{8})(?:[A-Za-z0-9]{4})?(?:[/#?].*)?$"
)
_BARE = re.compile(r"^[A-Za-z0-9]{8}$")


class LichessError(ProviderError):
    pass


class GameNotFound(LichessError):
    pass


class RateLimited(LichessError):
    pass


@dataclass(frozen=True)
class LichessGame:
    id: str
    pgn: str


def parse_game_ref(text: str) -> str | None:
    """8-character game id from a Lichess URL (game or game+player 12-char id) or a bare id."""
    text = text.strip()
    if _BARE.match(text):
        return text
    m = _REF.match(text)
    if not m:
        return None
    first = text.split("lichess.org/", 1)[1].split("/")[0].split("#")[0].split("?")[0]
    if first in {"study", "training", "tv", "api", "game", "analysis", "editor"}:
        return None
    return m.group(1)


def parse_ndjson(text: str) -> list[LichessGame]:
    games = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("id") and obj.get("pgn"):
            games.append(LichessGame(str(obj["id"]), str(obj["pgn"])))
    return games


class LichessClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        token: str | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_retries: int = 3,
    ) -> None:
        self.http = http
        self.token = token
        self.sleep = sleep
        self.max_retries = max_retries
        self._lock = asyncio.Lock()  # one request at a time

    async def _get(self, path: str, accept: str, params: dict[str, str]) -> httpx.Response:
        headers = {"Accept": accept, "User-Agent": USER_AGENT}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        async with self._lock:
            for attempt in range(self.max_retries + 1):
                resp = await self.http.get(BASE + path, params=params, headers=headers)
                if resp.status_code == 429:
                    if attempt == self.max_retries:
                        raise RateLimited("Lichess is rate limiting requests; try again later")
                    await self.sleep(BACKOFF_S * (attempt + 1))
                    continue
                if resp.status_code == 404:
                    raise GameNotFound("Lichess could not find that game or user")
                if resp.status_code >= 400:
                    raise LichessError(f"Lichess returned HTTP {resp.status_code}")
                return resp
        raise LichessError("unreachable")  # pragma: no cover

    async def fetch_game(self, game_id: str) -> str:
        resp = await self._get(
            f"/game/export/{game_id}",
            "application/x-chess-pgn",
            {"clocks": "true", "evals": "true", "opening": "true"},
        )
        return resp.text

    async def fetch_user_games(
        self,
        username: str,
        max_games: int = 20,
        since_ms: int | None = None,
        until_ms: int | None = None,
        perf_type: str | None = None,
        rated: bool | None = None,
    ) -> list[LichessGame]:
        params = {
            "max": str(min(max(max_games, 1), MAX_GAMES)),
            "pgnInBody": "true",
            "clocks": "true",
            "evals": "true",
            "opening": "true",
        }
        if since_ms is not None:
            params["since"] = str(since_ms)
        if until_ms is not None:
            params["until"] = str(until_ms)
        if perf_type:
            params["perfType"] = perf_type
        if rated is not None:
            params["rated"] = "true" if rated else "false"
        resp = await self._get(f"/api/games/user/{username}", "application/x-ndjson", params)
        return parse_ndjson(resp.text)
