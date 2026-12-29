"""What a small or free server needs."""
import threading

import pytest

from config import Settings, settings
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
