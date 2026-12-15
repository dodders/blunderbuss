import asyncio
from collections.abc import AsyncIterator

import pytest
from fakeredis import FakeAsyncRedis

from app.queue import Job, JobQueue, MemoryQueue, RedisQueue


@pytest.fixture(params=["memory", "redis"])
async def queue(request: pytest.FixtureRequest) -> AsyncIterator[JobQueue]:
    if request.param == "memory":
        yield MemoryQueue()
    else:
        client = FakeAsyncRedis()
        yield RedisQueue(client)
        await client.aclose()


JOB = Job(id="j1", review_id=7, game_id=3, user_id=1, preset="standard")


async def test_fifo_enqueue_dequeue_and_timeout(queue: JobQueue) -> None:
    assert await queue.dequeue(timeout=0.05) is None
    await queue.enqueue(JOB)
    await queue.enqueue(Job(id="j2", review_id=8, game_id=3, user_id=1, preset="quick"))
    assert await queue.dequeue(timeout=0.5) == JOB
    second = await queue.dequeue(timeout=0.5)
    assert second is not None and second.id == "j2"


async def test_state_snapshot_round_trip(queue: JobQueue) -> None:
    assert await queue.get_state("j1") is None
    await queue.set_state("j1", {"status": "running", "ply": 3, "total": 40, "user_id": 1})
    assert await queue.get_state("j1") == {
        "status": "running",
        "ply": 3,
        "total": 40,
        "user_id": 1,
    }


async def test_subscribers_see_later_state_changes(queue: JobQueue) -> None:
    seen: list[dict[str, object]] = []

    async def listen() -> None:
        async for event in queue.subscribe("j1"):
            seen.append(event)
            if event["status"] == "done":
                return

    task = asyncio.create_task(listen())
    await asyncio.sleep(0.05)  # let the subscription start
    await queue.set_state("j1", {"status": "running", "ply": 1, "total": 2})
    await queue.set_state("j1", {"status": "done", "ply": 2, "total": 2})
    await asyncio.wait_for(task, 2)
    assert [e["status"] for e in seen] == ["running", "done"]
