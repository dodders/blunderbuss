"""The review worker must be isolated: no internet, no ports, bounded CPU and memory."""

import yaml

from tests.test_compose_no_inbound import COMPOSE, load_services


def compose() -> dict:  # type: ignore[type-arg]
    return yaml.safe_load(COMPOSE.read_text())  # type: ignore[no-any-return]


def test_worker_runs_the_worker_module_from_the_api_image() -> None:
    w = load_services()["worker"]
    assert w["command"][-1] == "app.worker" or "app.worker" in " ".join(w["command"])
    assert not w.get("ports")


def test_worker_is_only_on_an_internal_network() -> None:
    data = compose()
    w = data["services"]["worker"]
    nets = list(w["networks"])
    assert nets, "worker must name its networks explicitly"
    for n in nets:
        assert data["networks"][n].get("internal") is True, f"{n} must be internal (no internet)"


def test_data_stores_are_internal_only_too() -> None:
    data = compose()
    for name in ("postgres", "redis"):
        for n in data["services"][name]["networks"]:
            assert data["networks"][n].get("internal") is True


def test_worker_has_cpu_and_memory_limits() -> None:
    limits = compose()["services"]["worker"]["deploy"]["resources"]["limits"]
    assert limits["cpus"] and limits["memory"]


def test_api_can_reach_both_networks() -> None:
    nets = set(compose()["services"]["api"]["networks"])
    assert len(nets) == 2
