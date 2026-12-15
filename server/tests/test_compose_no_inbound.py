"""Guards the PRD's "no inbound ports" rule on the Compose file.

All traffic must reach the stack through the Cloudflare Tunnel, which is an
outbound connection from the cloudflared container. Nothing may be published
on a non-loopback address. The API's 127.0.0.1 bind (for local development) is
allowed: loopback is not reachable from the router or the LAN.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

COMPOSE = Path(__file__).resolve().parents[2] / "deploy" / "docker-compose.yml"
LOOPBACK = {"127.0.0.1", "::1", "[::1]", "localhost"}


def load_services() -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(COMPOSE.read_text())
    services: dict[str, dict[str, Any]] = data["services"]
    return services


def published_host_ip(port: Any) -> str | None:
    """Host IP a port mapping binds to; "" means all interfaces; None means not published."""
    if isinstance(port, dict):
        if "published" not in port:
            return None
        return str(port.get("host_ip", ""))
    parts = str(port).split(":")
    if len(parts) == 1:  # "8000": container port only, published on a random host port
        return ""
    if len(parts) == 2:  # "8000:8000"
        return ""
    return ":".join(parts[:-2]).strip("[]") or ""  # "127.0.0.1:8000:8000"


def test_compose_defines_services() -> None:
    assert {"api", "postgres", "redis"} <= set(load_services())


@pytest.mark.parametrize("name", sorted(load_services()))
def test_published_ports_are_loopback_only(name: str) -> None:
    for port in load_services()[name].get("ports", []):
        ip = published_host_ip(port)
        assert ip in LOOPBACK, f"{name} publishes {port!r} on all interfaces; bind to 127.0.0.1"


@pytest.mark.parametrize("name", sorted(load_services()))
def test_no_host_network_mode(name: str) -> None:
    assert load_services()[name].get("network_mode") != "host"


def test_data_stores_publish_nothing() -> None:
    services = load_services()
    for name in ("postgres", "redis"):
        assert not services[name].get("ports"), f"{name} must not publish ports"


def test_cloudflared_is_the_ingress() -> None:
    svc = load_services()["cloudflared"]
    assert not svc.get("ports"), "the tunnel connector is outbound-only"
    assert "tunnel" in svc["command"] and "run" in svc["command"]
    assert "TUNNEL_TOKEN" in svc["environment"]
    assert svc["environment"]["TUNNEL_TOKEN"].startswith("${CLOUDFLARE_TUNNEL_TOKEN"), (
        "the token must come from .env, never be committed"
    )
    assert "api" in svc["depends_on"]
    assert svc.get("profiles") == ["tunnel"], "local dev must not need a tunnel token"
