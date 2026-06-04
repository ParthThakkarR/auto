"""LinkedIn public job search scraper.

Scrapes the public LinkedIn job search page (no login required).
LinkedIn shows ~25 results per page on the public view.
URL: https://www.linkedin.com/jobs/search?keywords={role}&location={location}&f_E=2

Rate limited with 5+ second delays and user-agent rotation.
Gracefully fails if blocked — never crashes the pipeline.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

SEARCH_URL = "https://www.linkedin.com/jobs/search"


class LinkedInScraper(BaseScraper):
    """Scrape jobs from LinkedIn public search pages."""

    source_name = "linkedin"

    def __init__(
        self,
        search_roles: list[str] | None = None,
        locations: list[str] | None = None,
        **kwargs,
    ):
        # Use slower rate limiting for LinkedIn
        from app.infrastructure.rate_limiter import ScraperRateLimiter
        kwargs.setdefault("rate_limiter", ScraperRateLimiter(delay_seconds=6.0))
        super().__init__(**kwargs)
        self.search_roles = search_roles or ["software engineer"]
        self.locations = locations or ["India"]

    async def scrape(self) -> list[RawJob]:
        """Run searches for each role+location combination."""
        all_jobs = []

        for role in self.search_roles[:5]:  # Limit to 5 role searches
            for location in self.locations[:2]:  # Limit to 2 locations
                try:
                    jobs = await self._search(role, location)
                    all_jobs.extend(jobs)
                except Exception as e:
                    logger.warning(
                        "linkedin_search_failed",
                        role=role,
                        location=location,
                        error=str(e),
                    )

        # Deduplicate by URL
        seen_urls = set()
        unique_jobs = []
        for job in all_jobs:
            if job.application_url not in seen_urls:
                seen_urls.add(job.application_url)
                unique_jobs.append(job)

        logger.info("linkedin_total_scraped", jobs=len(unique_jobs))
        return unique_jobs

    async def _search(self, role: str, location: str) -> list[RawJob]:
        """Search LinkedIn public job listings for a role+location."""
        params = {
            "keywords": role,
            "location": location,
            "f_E": "2",       # Entry level
            "f_TPR": "r604800",  # Past week
            "position": "1",
            "pageNum": "0",
        }

        try:
            response = await self._get(SEARCH_URL, params=params)
            html = response.text

            if "Sign in" in html and "job-search-card" not in html:
                logger.warning("linkedin_login_wall_hit", role=role)
                return []

            return self._parse_search_results(html)

        except Exception as e:
            logger.warning("linkedin_request_failed", error=str(e))
            return []

    def _parse_search_results(self, html: str) -> list[RawJob]:
        """Parse LinkedIn search results HTML."""
        jobs = []

        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # LinkedIn public job cards use various class patterns
            job_cards = soup.find_all("div", class_=re.compile(r"base-card|job-search-card"))

            if not job_cards:
                # Try alternative selectors
                job_cards = soup.find_all("li", class_=re.compile(r"result-card|jobs-search"))

            for card in job_cards[:25]:  # Max 25 per search
                try:
                    job = self._parse_card(card)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug("linkedin_card_parse_error", error=str(e))

        except ImportError:
            logger.warning("linkedin_bs4_not_installed")
        except Exception as e:
            logger.warning("linkedin_parse_failed", error=str(e))

        return jobs

    def _parse_card(self, card) -> RawJob | None:
        """Parse a single LinkedIn job card."""
        # Title
        title_el = card.find(class_=re.compile(r"base-search-card__title|job-title"))
        if not title_el:
            title_el = card.find("h3")
        title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            return None

        # Company
        company_el = card.find(class_=re.compile(r"base-search-card__subtitle|company-name"))
        if not company_el:
            company_el = card.find("h4")
        company = company_el.get_text(strip=True) if company_el else "Unknown"

        # Location
        location_el = card.find(class_=re.compile(r"job-search-card__location|job-location"))
        location = location_el.get_text(strip=True) if location_el else ""

        # URL
        link_el = card.find("a", href=re.compile(r"linkedin\.com/jobs"))
        if not link_el:
            link_el = card.find("a", href=True)
        url = ""
        if link_el:
            url = link_el.get("href", "")
            # Clean tracking params
            if "?" in url:
                url = url.split("?")[0]

        if not url:
            return None

        # Date (relative: "2 days ago", "1 week ago", etc.)
        date_el = card.find("time")
        date_posted = None
        if date_el:
            datetime_attr = date_el.get("datetime", "")
            if datetime_attr:
                try:
                    date_posted = date.fromisoformat(datetime_attr[:10])
                except ValueError:
                    pass

        if not date_posted:
            date_posted = date.today()

        return RawJob(
            company=company,
            role=title,
            location=location,
            description="",  # Public search doesn't include full JD
            application_url=url,
            date_posted=date_posted,
            source=self.source_name,
        )
