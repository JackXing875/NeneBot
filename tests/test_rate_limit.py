from __future__ import annotations

from nenebot.core import http
from nenebot.core.http import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_blocks_after_the_limit_until_the_window_passes(monkeypatch) -> None:
    clock = FakeClock()
    monkeypatch.setattr(http.time, "monotonic", clock)
    limiter = RateLimiter(limit=2, window_seconds=60)

    assert limiter.retry_after("a") is None
    assert limiter.retry_after("a") is None
    assert limiter.retry_after("a") == 60
    assert limiter.retry_after("b") is None  # clients are counted separately

    clock.now += 60
    assert limiter.retry_after("a") is None


def test_zero_limit_disables_rate_limiting() -> None:
    limiter = RateLimiter(limit=0, window_seconds=60)

    assert all(limiter.retry_after("a") is None for _ in range(100))


def test_idle_clients_are_forgotten(monkeypatch) -> None:
    clock = FakeClock()
    monkeypatch.setattr(http.time, "monotonic", clock)
    limiter = RateLimiter(limit=5, window_seconds=1)
    for client in range(10_001):
        limiter.retry_after(f"client-{client}")

    clock.now += 2
    limiter.retry_after("new-client")

    assert len(limiter._hits) == 1
