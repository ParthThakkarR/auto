"""Lever job board scraper — uses the public JSON API.

API endpoint: https://api.lever.co/v0/postings/{company}?mode=json
No authentication required. Returns structured JSON.
"""

from __future__ import annotations

from datetime import datetime
import re

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

API_BASE = "https://api.lever.co/v0/postings"


class LeverScraper(BaseScraper):
    """Scrape jobs from Lever public API."""

    source_name = "lever"

    def __init__(self, company_slugs: list[str], **kwargs):
        super().__init__(**kwargs)
        self.company_slugs = company_slugs

    async def scrape(self) -> list[RawJob]:
        """Fetch jobs from all configured Lever boards."""
        all_jobs = []

        for slug in self.company_slugs:
            try:
                jobs = await self._scrape_company(slug)
                all_jobs.extend(jobs)
            except Exception as e:
                logger.warning("lever_company_failed", company=slug, error=str(e))

        return all_jobs

    async def _scrape_company(self, slug: str) -> list[RawJob]:
        """Fetch jobs from a single Lever company page."""
        url = f"{API_BASE}/{slug}"
        response = await self._get(url, params={"mode": "json"})
        data = response.json()

        jobs = []
        if isinstance(data, list):
            for posting in data:
                try:
                    job = self._parse_posting(posting, slug)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug("lever_parse_error", error=str(e))

        logger.info("lever_company_scraped", company=slug, jobs=len(jobs))
        return jobs

    def _parse_posting(self, data: dict, company_slug: str) -> RawJob | None:
        """Parse a single Lever posting."""
        text = data.get("text", "")
        if not text:
            return None

        # Location
        categories = data.get("categories", {})
        location = categories.get("location", "")
        if isinstance(location, list):
            location = ", ".join(location)

        # Description
        description_parts = []
        desc_plain = data.get("descriptionPlain", "")
        if desc_plain:
            description_parts.append(desc_plain)

        # Additional lists (responsibilities, requirements)
        for lst in data.get("lists", []):
            list_text = lst.get("text", "")
            list_content = lst.get("content", "")
            if list_text:
                description_parts.append(f"\n{list_text}:")
            if list_content:
                # Remove HTML
                clean = re.sub(r'<[^>]+>', ' ', list_content)
                description_parts.append(clean)

        description = "\n".join(description_parts).strip()

        # Date
        date_posted = None
        created_at = data.get("createdAt")
        if created_at:
            try:
                date_posted = datetime.fromtimestamp(created_at / 1000).date()
            except (ValueError, TypeError, OSError):
                pass

        # Apply URL
        apply_url = data.get("applyUrl", "") or data.get("hostedUrl", "")

        return RawJob(
            company=company_slug.replace("-", " ").title(),
            role=text,
            location=location,
            description=description[:5000],
            application_url=apply_url,
            date_posted=date_posted,
            source=self.source_name,
        )
