"""The API container runs Stockfish, so it needs bounded CPU and memory; the database stays on an
internal network with no internet, and there is no queue, worker or sync service."""

import yaml

from tests.test_compose_no_inbound import COMPOSE


def compose() -> dict:  # type: ignore[type-arg]
    return yaml.safe_load(COMPOSE.read_text())  # type: ignore[no-any-return]


def test_only_api_postgres_and_the_tunnel_run() -> None:
    assert set(compose()["services"]) == {"api", "postgres", "cloudflared"}


def test_postgres_is_internal_only() -> None:
    data = compose()
    for n in data["services"]["postgres"]["networks"]:
        assert data["networks"][n].get("internal") is True


def test_api_reaches_the_internet_and_the_database() -> None:
    nets = set(compose()["services"]["api"]["networks"])
    assert len(nets) == 2


def test_api_has_cpu_and_memory_limits() -> None:
    limits = compose()["services"]["api"]["deploy"]["resources"]["limits"]
    assert limits["cpus"] and limits["memory"]
