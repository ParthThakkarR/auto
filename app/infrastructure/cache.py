"""In-memory caching with TTL support.

Used for JD analysis results (keyed by content hash),
embedding results, and LLM responses.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any


class TTLCache:
    """Simple thread-safe TTL cache."""

    def __init__(self, default_ttl: int = 3600):
        self._cache: dict[str, tuple[Any, float]] = {}
        self._default_ttl = default_ttl

    def get(self, key: str) -> Any | None:
        """Get value if not expired."""
        if key in self._cache:
            value, expiry = self._cache[key]
            if time.time() < expiry:
                return value
            del self._cache[key]
        return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """Set value with TTL in seconds."""
        expiry = time.time() + (ttl or self._default_ttl)
        self._cache[key] = (value, expiry)

    def delete(self, key: str) -> None:
        """Remove a key from cache."""
        self._cache.pop(key, None)

    def clear(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()

    def cleanup(self) -> int:
        """Remove expired entries, return count removed."""
        now = time.time()
        expired = [k for k, (_, exp) in self._cache.items() if now >= exp]
        for k in expired:
            del self._cache[k]
        return len(expired)


def content_hash(text: str) -> str:
    """Generate SHA-256 hash of text content for cache keying.

    Used to cache JD analysis results — if the same JD text
    is encountered again, we skip the LLM call.
    """
    return hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()


# Singleton caches
jd_analysis_cache = TTLCache(default_ttl=86400)  # 24 hours
embedding_cache = TTLCache(default_ttl=86400)
llm_response_cache = TTLCache(default_ttl=3600)  # 1 hour
