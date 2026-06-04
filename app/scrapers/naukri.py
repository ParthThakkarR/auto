"""Naukri job search scraper.

Hits the semi-public Naukri search API for job listings.
URL: https://www.naukri.com/jobapi/v3/search
Returns JSON with job listings including title, company, skills, JD URL.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

SEARCH_API = "https://www.naukri.com/jobapi/v3/search"


class NaukriScraper(BaseScraper):
    """Scrape jobs from Naukri job search API."""

    source_name = "naukri"

    def __init__(
        self,
        search_roles: list[str] | None = None,
        locations: list[str] | None = None,
        **kwargs,
    ):
        from app.infrastructure.rate_limiter import ScraperRateLimiter
        kwargs.setdefault("rate_limiter", ScraperRateLimiter(delay_seconds=5.0))
        super().__init__(**kwargs)
        self.search_roles = search_roles or ["software engineer"]
        self.locations = locations or ["India"]

    def _get_headers(self) -> dict[str, str]:
        """Override headers to match browser request pattern for Naukri."""
        headers = super()._get_headers()
        headers.update({
            "Accept": "application/json",
            "appid": "109",
            "systemid": "Starter",
            "Referer": "https://www.naukri.com/",
        })
        return headers

    async def scrape(self) -> list[RawJob]:
        """Run searches for each role."""
        all_jobs = []

        for role in self.search_roles[:5]:
            try:
                jobs = await self._search(role)
                all_jobs.extend(jobs)
            except Exception as e:
                logger.warning("naukri_search_failed", role=role, error=str(e))

        # Deduplicate by URL
        seen = set()
        unique = []
        for j in all_jobs:
            if j.application_url not in seen:
                seen.add(j.application_url)
                unique.append(j)

        logger.info("naukri_total_scraped", jobs=len(unique))
        return unique

    async def _search(self, role: str) -> list[RawJob]:
        """Search Naukri for a specific role."""
        params = {
            "noOfResults": "50",
            "urlType": "search_by_key_loc",
            "searchType": "adv",
            "keyword": role,
            "experience": "0",  # Freshers / 0 experience
            "sort": "date",
            "pageNo": "1",
        }

        try:
            response = await self._get(SEARCH_API, params=params)
            data = response.json()
            
            job_details = data.get("jobDetails", [])
            jobs = []

            for item in job_details:
                try:
                    job = self._parse_job(item)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug("naukri_parse_error", error=str(e))

            logger.info("naukri_search_scraped", role=role, jobs=len(jobs))
            return jobs

        except Exception as e:
            logger.warning("naukri_api_failed", role=role, error=str(e))
            return []

    def _parse_job(self, data: dict) -> RawJob | None:
        """Parse a single Naukri job entry."""
        title = data.get("title", "")
        if not title:
            return None

        company = data.get("companyName", "Unknown")

        # Location
        placeholders = data.get("placeholders", [])
        location = ""
        for ph in placeholders:
            if ph.get("type") == "location":
                location = ph.get("label", "")
                break
        if not location:
            location = data.get("ambiguityMessage", "India")

        # Experience
        experience = ""
        for ph in placeholders:
            if ph.get("type") == "experience":
                experience = ph.get("label", "")
                break

        # Description / snippet
        description = data.get("jobDescription", "")
        if not description:
            description = data.get("snippet", "")

        # Tags / skills
        tags = data.get("tagsAndSkills", "")
        skills = [s.strip() for s in tags.split(",")] if tags else []

        # Date
        date_posted = None
        created = data.get("createdDate") or data.get("footerPlaceholderLabel", "")
        if created:
            try:
                # Naukri uses epoch milliseconds
                if isinstance(created, (int, float)):
                    date_posted = datetime.fromtimestamp(created / 1000).date()
            except (ValueError, TypeError, OSError):
                pass

        # URL
        jd_url = data.get("jdURL", "")
        if jd_url and not jd_url.startswith("http"):
            jd_url = f"https://www.naukri.com{jd_url}"

        if not jd_url:
            return None

        return RawJob(
            company=company,
            role=title,
            location=location,
            description=description[:5000],
            application_url=jd_url,
            date_posted=date_posted or date.today(),
            source=self.source_name,
            skills=skills,
            experience_required=experience,
        )
