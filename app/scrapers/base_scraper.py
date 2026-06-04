"""Abstract base class for all job scrapers.

Provides rate limiting, user-agent rotation, retry logic,
and a standardized RawJob output format.
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date

import httpx

from app.infrastructure.rate_limiter import ScraperRateLimiter
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


@dataclass
class RawJob:
    """Standardized job data from any scraper."""
    company: str
    role: str
    location: str = ""
    description: str = ""
    application_url: str = ""
    date_posted: date | None = None
    source: str = ""
    skills: list[str] = field(default_factory=list)
    experience_required: str = ""


class BaseScraper(ABC):
    """Abstract base class for job scrapers."""

    source_name: str = "unknown"

    def __init__(
        self,
        rate_limiter: ScraperRateLimiter | None = None,
        user_agents: list[str] | None = None,
        timeout: int = 30,
    ):
        self.rate_limiter = rate_limiter or ScraperRateLimiter(delay_seconds=3.0)
        self.user_agents = user_agents or [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        ]
        self.timeout = timeout

    def _get_headers(self) -> dict[str, str]:
        """Get request headers with rotated user agent."""
        return {
            "User-Agent": random.choice(self.user_agents),
            "Accept": "application/json, text/html, */*",
            "Accept-Language": "en-US,en;q=0.9",
        }

    async def _get(self, url: str, **kwargs) -> httpx.Response:
        """Make a rate-limited HTTP GET request."""
        await self.rate_limiter.acquire(self.source_name)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                url,
                headers=self._get_headers(),
                follow_redirects=True,
                **kwargs,
            )
            response.raise_for_status()
            return response

    @abstractmethod
    async def scrape(self) -> list[RawJob]:
        """Scrape job listings. Must be implemented by subclasses."""
        ...

    async def safe_scrape(self) -> list[RawJob]:
        """Scrape with error handling — never crashes the pipeline."""
        try:
            jobs = await self.scrape()
            logger.info(
                "scrape_complete",
                source=self.source_name,
                jobs_found=len(jobs),
            )
            return jobs
        except Exception as e:
            logger.error(
                "scrape_failed",
                source=self.source_name,
                error=str(e),
                error_type=type(e).__name__,
            )
            return []
