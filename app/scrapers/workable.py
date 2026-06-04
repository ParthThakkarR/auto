"""Workable job board scraper — uses the public widget API.

API endpoint: https://apply.workable.com/api/v3/accounts/{company}/jobs
No authentication required. Returns structured JSON.
"""

from __future__ import annotations

from datetime import datetime
import re

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

API_BASE = "https://apply.workable.com/api/v3/accounts"


class WorkableScraper(BaseScraper):
    """Scrape jobs from Workable public job boards."""

    source_name = "workable"

    def __init__(self, company_slugs: list[str], **kwargs):
        super().__init__(**kwargs)
        self.company_slugs = company_slugs

    async def scrape(self) -> list[RawJob]:
        """Fetch jobs from all configured Workable boards."""
        all_jobs = []

        for slug in self.company_slugs:
            try:
                jobs = await self._scrape_company(slug)
                all_jobs.extend(jobs)
            except Exception as e:
                logger.warning("workable_company_failed", company=slug, error=str(e))

        return all_jobs

    async def _scrape_company(self, slug: str) -> list[RawJob]:
        """Fetch jobs from a single Workable company board."""
        url = f"{API_BASE}/{slug}/jobs"

        # Workable uses POST for their job listing API
        import httpx
        await self.rate_limiter.acquire(self.source_name)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                url,
                headers=self._get_headers(),
                json={"query": "", "location": [], "department": [], "worktype": []},
                follow_redirects=True,
            )
            response.raise_for_status()
            data = response.json()

        jobs = []
        results = data.get("results", [])
        for job_data in results:
            try:
                job = self._parse_job(job_data, slug)
                if job:
                    jobs.append(job)
            except Exception as e:
                logger.debug("workable_parse_error", error=str(e))

        logger.info("workable_company_scraped", company=slug, jobs=len(jobs))
        return jobs

    def _parse_job(self, data: dict, company_slug: str) -> RawJob | None:
        """Parse a single Workable job entry."""
        title = data.get("title", "")
        if not title:
            return None

        # Location
        location = ""
        loc_data = data.get("location", {})
        if isinstance(loc_data, dict):
            city = loc_data.get("city", "")
            country = loc_data.get("country", "")
            location = f"{city}, {country}".strip(", ")
        elif isinstance(loc_data, str):
            location = loc_data

        # Description
        description = data.get("description", "")
        if description:
            description = re.sub(r'<[^>]+>', ' ', description)
            description = re.sub(r'\s+', ' ', description).strip()

        # Company
        company = company_slug.replace("-", " ").title()

        # Date
        date_posted = None
        published = data.get("published") or data.get("created_at")
        if published:
            try:
                date_posted = datetime.fromisoformat(
                    str(published).replace("Z", "+00:00")
                ).date()
            except (ValueError, TypeError):
                pass

        # Job URL
        shortcode = data.get("shortcode", "")
        app_url = f"https://apply.workable.com/{company_slug}/j/{shortcode}/"

        # Work type
        work_type = data.get("type", "")

        return RawJob(
            company=company,
            role=title,
            location=location or work_type or "Unknown",
            description=description[:5000],
            application_url=app_url,
            date_posted=date_posted,
            source=self.source_name,
        )
