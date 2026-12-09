"""Fixed-window rate limiter (auth brute-force guard, THREAT T09).

In-process limiter for the single-instance demo; a shared store (Redis) is a
deployment concern recorded for release hardening, not hidden here.
"""

from collections.abc import Callable
from datetime import UTC, datetime


class RateLimiter:
    def __init__(
        self,
        limit: int = 5,
        window_seconds: int = 60,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock or (lambda: datetime.now(UTC))
        self._buckets: dict[str, tuple[datetime, int]] = {}

    def allow(self, key: str) -> bool:
        now = self._clock()
        start, count = self._buckets.get(key, (now, 0))
        if (now - start).total_seconds() >= self._window:
            start, count = now, 0
        if count >= self._limit:
            self._buckets[key] = (start, count)
            return False
        self._buckets[key] = (start, count + 1)
        return True
