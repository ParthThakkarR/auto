"""Greenhouse job board scraper — uses the public JSON API.

API endpoint: https://boards-api.greenhouse.io/v1/boards/{token}/jobs
No authentication required. Returns structured JSON.
"""

from __future__ import annotations

from datetime import datetime

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

API_BASE = "https://boards-api.greenhouse.io/v1/boards"


class GreenhouseScraper(BaseScraper):
    """Scrape jobs from Greenhouse public API."""

    source_name = "greenhouse"

    def __init__(self, board_tokens: list[str], **kwargs):
        super().__init__(**kwargs)
        self.board_tokens = board_tokens

    async def scrape(self) -> list[RawJob]:
        """Fetch jobs from all configured Greenhouse boards."""
        all_jobs = []

        for token in self.board_tokens:
            try:
                jobs = await self._scrape_board(token)
                all_jobs.extend(jobs)
            except Exception as e:
                logger.warning(
                    "greenhouse_board_failed",
                    board=token,
                    error=str(e),
                )

        return all_jobs

    async def _scrape_board(self, token: str) -> list[RawJob]:
        """Fetch jobs from a single Greenhouse board."""
        url = f"{API_BASE}/{token}/jobs"
        response = await self._get(url, params={"content": "true"})
        data = response.json()

        jobs = []
        for job_data in data.get("jobs", []):
            try:
                job = self._parse_job(job_data, token)
                if job:
                    jobs.append(job)
            except Exception as e:
                logger.debug("greenhouse_parse_error", error=str(e))

        logger.info("greenhouse_board_scraped", board=token, jobs=len(jobs))
        return jobs

    def _parse_job(self, data: dict, board_token: str) -> RawJob | None:
        """Parse a single Greenhouse job entry."""
        title = data.get("title", "")
        if not title:
            return None

        # Extract location
        location = ""
        loc_data = data.get("location", {})
        if isinstance(loc_data, dict):
            location = loc_data.get("name", "")

        # Extract description (HTML content)
        description = ""
        content = data.get("content", "")
        if content:
            # Simple HTML tag removal
            import re
            description = re.sub(r'<[^>]+>', ' ', content)
            description = re.sub(r'\s+', ' ', description).strip()

        # Parse date
        date_posted = None
        updated = data.get("updated_at", "")
        if updated:
            try:
                date_posted = datetime.fromisoformat(
                    updated.replace("Z", "+00:00")
                ).date()
            except (ValueError, TypeError):
                pass

        # Build application URL
        absolute_url = data.get("absolute_url", "")
        app_url = absolute_url or f"https://boards.greenhouse.io/{board_token}/jobs/{data.get('id', '')}"

        # Extract metadata (departments)
        departments = [d.get("name", "") for d in data.get("departments", [])]

        return RawJob(
            company=board_token.replace("-", " ").title(),
            role=title,
            location=location,
            description=description[:5000],
            application_url=app_url,
            date_posted=date_posted,
            source=self.source_name,
        )
