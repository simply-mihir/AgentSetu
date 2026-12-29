"""What a small or free server needs."""
import threading
from datetime import datetime, timezone

import httpx
import pytest
from pydantic import ValidationError

from config import Settings, settings
from services import keep_awake
from utils import background


def test_the_address_comes_from_render(monkeypatch):
    monkeypatch.delenv("BASE_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com")
    assert Settings(_env_file=None).base_url == "https://x.onrender.com"
    monkeypatch.setenv("BASE_URL", "https://api.example.com")
    assert Settings(_env_file=None).base_url == "https://api.example.com"


@pytest.mark.parametrize("limit,idle,runs", [(0, 9999, True), (10, 9 * 60, True), (10, 11 * 60, False)])
def test_jobs_pause_while_nobody_is_here(monkeypatch, limit, idle, runs):
    monkeypatch.setattr(settings, "jobs_idle_minutes", limit)
    monkeypatch.setattr(background, "_last_used", background.time.monotonic() - idle)
    ran = threading.Event()
    stop = background.repeat("test", lambda run: ran.set(), minutes=0.001, first_wait=0)
    assert ran.wait(0.4) == runs
    if not runs:
        background.used()
        assert ran.wait(2)  # goes on by itself
    stop.set()


def test_requests_count_as_use_but_health_checks_do_not(client, monkeypatch):
    monkeypatch.setattr(background, "_last_used", 0.0)
    for path in ("/health", "/ready", "/"):
        client.get(path)
    assert background._last_used == 0
    client.get("/v1/merchants/")
    assert background._last_used > 0


@pytest.mark.parametrize("hours,utc,awake", [
    ("8-24", (2, 29), False), ("8-24", (2, 30), True), ("8-24", (18, 29), True), ("8-24", (18, 30), False),
    ("0-24", (22, 0), True), ("", (12, 0), False),
])
def test_awake_hours_are_in_india(monkeypatch, hours, utc, awake):
    monkeypatch.setattr(settings, "awake_hours", hours)
    assert keep_awake.is_awake_time(datetime(2026, 12, 30, *utc, tzinfo=timezone.utc)) == awake


def test_it_calls_its_own_address_even_without_visitors(monkeypatch):
    called, address = threading.Event(), []
    monkeypatch.setattr(httpx, "get", lambda url, **_: (address.append(url), called.set(), httpx.Response(200, request=httpx.Request("GET", url)))[-1])
    monkeypatch.setattr(settings, "awake_hours", "0-24")
    monkeypatch.setattr(settings, "base_url", "https://x.onrender.com")
    monkeypatch.setattr(settings, "jobs_idle_minutes", 10)
    monkeypatch.setattr(background, "_last_used", background.time.monotonic() - 9999)
    monkeypatch.setattr(keep_awake, "EVERY_MINUTES", 0.001)
    stop = keep_awake.start_keep_awake()
    assert called.wait(2)
    stop.set()
    assert address[0] == "https://x.onrender.com/health"


@pytest.mark.parametrize("hours", ["8", "8-25", "24-8", "always"])
def test_wrong_awake_hours_are_refused(hours):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, awake_hours=hours)


def test_it_does_not_call_itself_by_default():
    assert keep_awake.start_keep_awake() is None
