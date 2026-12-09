"""Fixed-window rate limiter (M4.3 RED, T09)."""

from datetime import datetime, timedelta, timezone

from retailops.application.rate_limit import RateLimiter


def test_rate_limiter_blocks_after_limit_and_resets() -> None:
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    limiter = RateLimiter(limit=3, window_seconds=60, clock=lambda: now)
    assert limiter.allow("user-a") is True
    assert limiter.allow("user-a") is True
    assert limiter.allow("user-a") is True
    assert limiter.allow("user-a") is False
    assert limiter.allow("user-b") is True

    later = [now + timedelta(seconds=61)]
    limiter2 = RateLimiter(limit=1, window_seconds=60, clock=lambda: later[0])
    assert limiter2.allow("user-a") is True
