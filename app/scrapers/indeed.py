"""Indeed public job search scraper.

Scrapes the public Indeed search results page.
URL: https://www.indeed.com/jobs?q={role}&fromage=7
No login required. Rate limited with random delays.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

SEARCH_URL = "https://www.indeed.com/jobs"


class IndeedScraper(BaseScraper):
    """Scrape jobs from Indeed public search page."""

    source_name = "indeed"

    def __init__(
        self,
        search_roles: list[str] | None = None,
        locations: list[str] | None = None,
        **kwargs,
    ):
        from app.infrastructure.rate_limiter import ScraperRateLimiter
        kwargs.setdefault("rate_limiter", ScraperRateLimiter(delay_seconds=6.0))
        super().__init__(**kwargs)
        self.search_roles = search_roles or ["software engineer"]
        self.locations = locations or ["Remote"]

    async def scrape(self) -> list[RawJob]:
        """Run searches for each role+location."""
        all_jobs = []

        for role in self.search_roles[:3]:  # Limit searches
            for location in self.locations[:2]:
                try:
                    jobs = await self._search(role, location)
                    all_jobs.extend(jobs)
                except Exception as e:
                    logger.warning(
                        "indeed_search_failed",
                        role=role,
                        location=location,
                        error=str(e),
                    )

        # Deduplicate
        seen = set()
        unique = []
        for j in all_jobs:
            if j.application_url not in seen:
                seen.add(j.application_url)
                unique.append(j)

        logger.info("indeed_total_scraped", jobs=len(unique))
        return unique

    async def _search(self, role: str, location: str) -> list[RawJob]:
        """Search Indeed for jobs."""
        params = {
            "q": role,
            "l": location,
            "fromage": "7",  # Last 7 days
            "sort": "date",
            "limit": "25",
        }

        try:
            response = await self._get(SEARCH_URL, params=params)
            html = response.text

            # Check for blocking
            if "captcha" in html.lower() or "unusual traffic" in html.lower():
                logger.warning("indeed_blocked", role=role)
                return []

            return self._parse_results(html)

        except Exception as e:
            logger.warning("indeed_request_failed", error=str(e))
            return []

    def _parse_results(self, html: str) -> list[RawJob]:
        """Parse Indeed search results HTML."""
        jobs = []

        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # Indeed uses various card structures
            job_cards = soup.find_all("div", class_=re.compile(r"job_seen_beacon|cardOutline|result"))

            if not job_cards:
                # Try broader selectors
                job_cards = soup.find_all("td", class_=re.compile(r"resultContent"))

            for card in job_cards[:25]:
                try:
                    job = self._parse_card(card)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug("indeed_card_parse_error", error=str(e))

        except ImportError:
            logger.warning("indeed_bs4_not_installed")
        except Exception as e:
            logger.warning("indeed_html_parse_failed", error=str(e))

        return jobs

    def _parse_card(self, card) -> RawJob | None:
        """Parse a single Indeed job card."""
        # Title
        title_el = (
            card.find("h2", class_=re.compile(r"jobTitle"))
            or card.find(class_=re.compile(r"title"))
            or card.find("a", class_=re.compile(r"jcs-JobTitle"))
        )
        title = ""
        if title_el:
            # Get text from nested span if exists
            span = title_el.find("span")
            title = (span or title_el).get_text(strip=True)

        if not title:
            return None

        # Company
        company_el = (
            card.find("span", {"data-testid": "company-name"})
            or card.find(class_=re.compile(r"companyName|company"))
        )
        company = company_el.get_text(strip=True) if company_el else "Unknown"

        # Location
        location_el = (
            card.find("div", {"data-testid": "text-location"})
            or card.find(class_=re.compile(r"companyLocation|location"))
        )
        location = location_el.get_text(strip=True) if location_el else ""

        # URL
        link_el = card.find("a", href=True)
        url = ""
        if link_el:
            href = link_el.get("href", "")
            if href.startswith("/"):
                url = f"https://www.indeed.com{href}"
            elif href.startswith("http"):
                url = href

            # Clean tracking params but keep job key
            if "clk" in url:
                # Keep the base URL with jk parameter
                jk_match = re.search(r'jk=([a-f0-9]+)', url)
                if jk_match:
                    url = f"https://www.indeed.com/viewjob?jk={jk_match.group(1)}"

        if not url:
            return None

        # Snippet/description
        snippet_el = card.find(class_=re.compile(r"job-snippet|snippet"))
        description = snippet_el.get_text(strip=True) if snippet_el else ""

        # Date
        date_el = card.find(class_=re.compile(r"date|postedDate"))
        date_posted = date.today()  # Default to today
        if date_el:
            text = date_el.get_text(strip=True).lower()
            days_match = re.search(r'(\d+)\s*day', text)
            if days_match:
                date_posted = date.today() - timedelta(days=int(days_match.group(1)))
            elif "today" in text or "just posted" in text:
                date_posted = date.today()

        return RawJob(
            company=company,
            role=title,
            location=location,
            description=description[:5000],
            application_url=url,
            date_posted=date_posted,
            source=self.source_name,
        )
