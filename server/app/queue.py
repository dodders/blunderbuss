"""Job queue and progress channel.

`RedisQueue` is the real one (a list for jobs, a key for the latest state, pub/sub for
progress); `MemoryQueue` is for tests. Jobs sit in a Redis list, so with AOF persistence they
survive restarts. State carries the owner's user id so the API can authorise SSE access.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from redis.asyncio import Redis

JOBS_KEY = "bb:jobs"
STATE_TTL_S = 24 * 3600
TERMINAL = ("done", "failed")


@dataclass(frozen=True)
class Job:
    id: str
    review_id: int
    game_id: int
    user_id: int
    preset: str


class JobQueue(Protocol):
    async def enqueue(self, job: Job) -> None: ...
    async def dequeue(self, timeout: float) -> Job | None: ...
    async def set_state(self, job_id: str, state: dict[str, Any]) -> None: ...
    async def get_state(self, job_id: str) -> dict[str, Any] | None: ...
    def subscribe(self, job_id: str) -> AsyncIterator[dict[str, Any]]: ...


class MemoryQueue:
    def __init__(self) -> None:
        self._jobs: asyncio.Queue[Job] = asyncio.Queue()
        self._state: dict[str, dict[str, Any]] = {}
        self._subs: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    async def enqueue(self, job: Job) -> None:
        await self._jobs.put(job)

    async def dequeue(self, timeout: float) -> Job | None:
        try:
            return await asyncio.wait_for(self._jobs.get(), timeout)
        except TimeoutError:
            return None

    async def set_state(self, job_id: str, state: dict[str, Any]) -> None:
        self._state[job_id] = dict(state)
        for q in self._subs.get(job_id, []):
            q.put_nowait(dict(state))

    async def get_state(self, job_id: str) -> dict[str, Any] | None:
        s = self._state.get(job_id)
        return dict(s) if s else None

    async def subscribe(self, job_id: str) -> AsyncIterator[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subs.setdefault(job_id, []).append(q)
        try:
            while True:
                yield await q.get()
        finally:
            self._subs[job_id].remove(q)


def make_redis(url: str) -> Redis:
    """A client for blocking use. redis-py 8 defaults to a 5 s socket timeout, which a 5 s BRPOP
    (the worker's idle wait) or an idle pub/sub subscription (SSE) runs into and dies with a
    TimeoutError. No socket timeout, plus a periodic health check, keeps long waits working."""
    return Redis.from_url(url, socket_timeout=None, health_check_interval=30)


class RedisQueue:
    def __init__(self, client: Redis) -> None:
        self.r = client

    async def enqueue(self, job: Job) -> None:
        await self.r.lpush(JOBS_KEY, json.dumps(asdict(job)))

    async def dequeue(self, timeout: float) -> Job | None:
        item = await self.r.brpop([JOBS_KEY], timeout=max(timeout, 0.01))
        return Job(**json.loads(item[1])) if item else None

    async def set_state(self, job_id: str, state: dict[str, Any]) -> None:
        payload = json.dumps(state)
        await self.r.set(f"bb:job:{job_id}", payload, ex=STATE_TTL_S)
        await self.r.publish(f"bb:events:{job_id}", payload)

    async def get_state(self, job_id: str) -> dict[str, Any] | None:
        raw = await self.r.get(f"bb:job:{job_id}")
        return json.loads(raw) if raw else None

    async def subscribe(self, job_id: str) -> AsyncIterator[dict[str, Any]]:
        pubsub = self.r.pubsub()
        await pubsub.subscribe(f"bb:events:{job_id}")
        try:
            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg is not None:
                    yield json.loads(msg["data"])
        finally:
            await pubsub.unsubscribe(f"bb:events:{job_id}")
            await pubsub.aclose()
