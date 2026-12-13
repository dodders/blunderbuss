from fastapi.testclient import TestClient

from app.main import create_app


def make_client(db_ok: bool = True, redis_ok: bool = True) -> TestClient:
    async def db() -> bool:
        return db_ok

    async def redis() -> bool:
        return redis_ok

    return TestClient(create_app(checks={"postgres": db, "redis": redis}))


def test_health_ok_when_dependencies_up() -> None:
    r = make_client().get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"postgres": "ok", "redis": "ok"}


def test_health_degraded_when_a_dependency_is_down() -> None:
    r = make_client(redis_ok=False).get("/api/v1/health")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"] == "down"
    assert body["checks"]["postgres"] == "ok"


def test_health_survives_a_check_that_raises() -> None:
    async def boom() -> bool:
        raise RuntimeError("nope")

    client = TestClient(create_app(checks={"postgres": boom}))
    r = client.get("/api/v1/health")
    assert r.status_code == 503
    assert r.json()["checks"]["postgres"] == "down"


def test_root_health_alias_for_container_probes() -> None:
    assert make_client().get("/health").status_code == 200
