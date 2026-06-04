"""Rate limiter for scrapers and LLM calls.

Provides token-bucket rate limiting per source to
prevent API throttling and site bans.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict


class RateLimiter:
    """Async token-bucket rate limiter."""

    def __init__(self, calls_per_minute: int = 60):
        self.calls_per_minute = calls_per_minute
        self.interval = 60.0 / calls_per_minute
        self._last_call: dict[str, float] = defaultdict(float)
        self._lock = asyncio.Lock()

    async def acquire(self, key: str = "default") -> None:
        """Wait until rate limit allows the next call."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call[key]
            if elapsed < self.interval:
                await asyncio.sleep(self.interval - elapsed)
            self._last_call[key] = time.monotonic()


class ScraperRateLimiter(RateLimiter):
    """Rate limiter specifically for web scrapers with per-domain tracking."""

    def __init__(self, delay_seconds: float = 3.0):
        # Convert delay to calls per minute
        calls_per_minute = max(1, int(60.0 / delay_seconds))
        super().__init__(calls_per_minute)
        self.delay_seconds = delay_seconds

    async def acquire(self, domain: str = "default") -> None:
        """Wait between requests to the same domain."""
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call[domain]
            if elapsed < self.delay_seconds:
                await asyncio.sleep(self.delay_seconds - elapsed)
            self._last_call[domain] = time.monotonic()


# Singleton instances
llm_rate_limiter = RateLimiter(calls_per_minute=60)
scraper_rate_limiter = ScraperRateLimiter(delay_seconds=3.0)
