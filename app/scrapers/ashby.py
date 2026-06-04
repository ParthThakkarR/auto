"""Ashby job board scraper — uses the public posting API.

API endpoint: https://api.ashbyhq.com/posting-api/job-board/{org}
No authentication required. Returns structured JSON with job postings.
"""

from __future__ import annotations

from datetime import datetime
import re

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

API_BASE = "https://api.ashbyhq.com/posting-api/job-board"


class AshbyScraper(BaseScraper):
    """Scrape jobs from Ashby public posting API."""

    source_name = "ashby"

    def __init__(self, org_slugs: list[str], **kwargs):
        super().__init__(**kwargs)
        self.org_slugs = org_slugs

    async def scrape(self) -> list[RawJob]:
        """Fetch jobs from all configured Ashby boards."""
        all_jobs = []

        for slug in self.org_slugs:
            try:
                jobs = await self._scrape_org(slug)
                all_jobs.extend(jobs)
            except Exception as e:
                logger.warning("ashby_org_failed", org=slug, error=str(e))

        return all_jobs

    async def _scrape_org(self, slug: str) -> list[RawJob]:
        """Fetch jobs from a single Ashby org."""
        url = f"{API_BASE}/{slug}"
        response = await self._get(url)
        data = response.json()

        jobs = []
        job_list = data.get("jobs", [])
        for job_data in job_list:
            try:
                job = self._parse_job(job_data, slug)
                if job:
                    jobs.append(job)
            except Exception as e:
                logger.debug("ashby_parse_error", error=str(e))

        logger.info("ashby_org_scraped", org=slug, jobs=len(jobs))
        return jobs

    def _parse_job(self, data: dict, org_slug: str) -> RawJob | None:
        """Parse a single Ashby job entry."""
        title = data.get("title", "")
        if not title:
            return None

        # Location
        location = data.get("location", "")
        if isinstance(location, dict):
            location = location.get("name", "")

        # Sometimes location is in locationName
        if not location:
            location = data.get("locationName", "")

        # Description
        description = ""
        desc_html = data.get("descriptionHtml", "") or data.get("description", "")
        if desc_html:
            description = re.sub(r'<[^>]+>', ' ', desc_html)
            description = re.sub(r'\s+', ' ', description).strip()

        # Company name from org slug
        company = org_slug.replace("-", " ").title()

        # Date
        date_posted = None
        published = data.get("publishedAt") or data.get("updatedAt")
        if published:
            try:
                if isinstance(published, (int, float)):
                    date_posted = datetime.fromtimestamp(published / 1000).date()
                else:
                    date_posted = datetime.fromisoformat(
                        str(published).replace("Z", "+00:00")
                    ).date()
            except (ValueError, TypeError, OSError):
                pass

        # Job URL
        job_id = data.get("id", "")
        app_url = data.get("applyUrl", "") or data.get("jobUrl", "")
        if not app_url:
            app_url = f"https://jobs.ashbyhq.com/{org_slug}/{job_id}"

        # Department
        department = data.get("department", "")
        if isinstance(department, dict):
            department = department.get("name", "")

        return RawJob(
            company=company,
            role=title,
            location=location,
            description=description[:5000],
            application_url=app_url,
            date_posted=date_posted,
            source=self.source_name,
        )
