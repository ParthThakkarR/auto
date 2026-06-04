"""YC Jobs (Work at a Startup) scraper.

Scrapes the YC job board via HTTP requests.
"""

from __future__ import annotations

import re
from datetime import date

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

YC_JOBS_URL = "https://www.workatastartup.com/companies"


class YCJobsScraper(BaseScraper):
    """Scrape jobs from Y Combinator's Work at a Startup."""

    source_name = "yc_jobs"

    def __init__(self, search_query: str = "software engineer", **kwargs):
        super().__init__(**kwargs)
        self.search_query = search_query

    async def scrape(self) -> list[RawJob]:
        """Fetch jobs from YC's job board API."""
        try:
            # YC uses an internal API — try the JSON endpoint
            api_url = "https://www.workatastartup.com/companies/fetch"
            response = await self._get(
                api_url,
                params={
                    "query": self.search_query,
                    "page": 1,
                },
            )

            data = response.json()
            companies = data if isinstance(data, list) else data.get("companies", [])

            jobs = []
            for company in companies[:50]:  # Limit to 50 companies
                company_jobs = self._parse_company(company)
                jobs.extend(company_jobs)

            return jobs

        except Exception as e:
            logger.warning("yc_api_failed", error=str(e))
            # Fallback: try scraping the HTML page
            return await self._scrape_html()

    def _parse_company(self, data: dict) -> list[RawJob]:
        """Parse company data from YC API."""
        company_name = data.get("name", "")
        jobs = []

        for job in data.get("jobs", []):
            title = job.get("title", "")
            if not title:
                continue

            location = job.get("location", "")
            description = job.get("description", "")
            url = job.get("url", f"https://www.workatastartup.com/jobs/{job.get('id', '')}")

            jobs.append(RawJob(
                company=company_name,
                role=title,
                location=location,
                description=description[:5000] if description else "",
                application_url=url,
                date_posted=date.today(),  # YC doesn't expose exact dates
                source=self.source_name,
            ))

        return jobs

    async def _scrape_html(self) -> list[RawJob]:
        """Fallback HTML scraper for YC jobs."""
        try:
            response = await self._get(YC_JOBS_URL)
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(response.text, "lxml")
            jobs = []

            # Parse job listings from HTML
            for card in soup.select("[class*='job'], [class*='company-card']")[:30]:
                title_el = card.select_one("h3, h4, [class*='title']")
                company_el = card.select_one("[class*='company'], h2")
                link_el = card.select_one("a[href]")

                if title_el and company_el:
                    jobs.append(RawJob(
                        company=company_el.get_text(strip=True),
                        role=title_el.get_text(strip=True),
                        application_url=link_el["href"] if link_el else "",
                        date_posted=date.today(),
                        source=self.source_name,
                    ))

            return jobs

        except Exception as e:
            logger.warning("yc_html_scrape_failed", error=str(e))
            return []
