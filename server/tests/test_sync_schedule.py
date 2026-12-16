from datetime import UTC, datetime, timedelta

import yaml

from app.sync import seconds_until_hour
from tests.test_compose_no_inbound import COMPOSE, load_services


def at(h: int, m: int = 0) -> datetime:
    return datetime(2026, 12, 15, h, m, tzinfo=UTC)


def test_waits_until_today_when_the_hour_is_still_ahead() -> None:
    assert seconds_until_hour(3, at(1, 30)) == 90 * 60


def test_waits_until_tomorrow_when_the_hour_has_passed() -> None:
    assert seconds_until_hour(3, at(4)) == 23 * 3600


def test_exactly_on_the_hour_waits_a_full_day() -> None:
    assert seconds_until_hour(3, at(3)) == 24 * 3600


def test_crosses_a_month_end() -> None:
    now = datetime(2026, 12, 31, 23, 0, tzinfo=UTC)
    assert seconds_until_hour(1, now) == 2 * 3600
    assert (now + timedelta(seconds=2 * 3600)).day == 1


def test_compose_has_a_nightly_sync_service_with_internet_but_no_ports() -> None:
    svc = load_services()["sync"]
    assert "app.sync" in " ".join(svc["command"]) and "--nightly" in svc["command"]
    assert not svc.get("ports")
    data = yaml.safe_load(COMPOSE.read_text())
    nets = set(svc["networks"])
    # It calls Lichess and Chess.com (default network) and reads Postgres/Redis (backend).
    assert nets == {"default", "backend"}
    assert data["networks"]["backend"]["internal"] is True
