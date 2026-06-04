"""RemoteOK job board scraper — uses the free public JSON API.

API endpoint: https://remoteok.com/api
No authentication required. Returns JSON array of remote jobs.
First element is a metadata/legal notice object, skip it.
"""

from __future__ import annotations

from datetime import datetime, date

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

API_URL = "https://remoteok.com/api"


class RemoteOKScraper(BaseScraper):
    """Scrape remote jobs from RemoteOK public API."""

    source_name = "remoteok"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    async def scrape(self) -> list[RawJob]:
        """Fetch remote jobs from RemoteOK API."""
        try:
            response = await self._get(API_URL)
            data = response.json()

            if not isinstance(data, list):
                logger.warning("remoteok_unexpected_format")
                return []

            jobs = []
            # First element is a legal/metadata notice — skip it
            for item in data[1:100]:  # Limit to 100 jobs
                try:
                    job = self._parse_job(item)
                    if job:
                        jobs.append(job)
                except Exception as e:
                    logger.debug("remoteok_parse_error", error=str(e))

            logger.info("remoteok_scraped", jobs=len(jobs))
            return jobs

        except Exception as e:
            logger.warning("remoteok_api_failed", error=str(e))
            return []

    def _parse_job(self, data: dict) -> RawJob | None:
        """Parse a single RemoteOK job entry."""
        position = data.get("position", "")
        if not position:
            return None

        company = data.get("company", "Unknown")
        location = data.get("location", "Remote")
        if not location:
            location = "Remote"

        # Description
        description = data.get("description", "")
        if description:
            # Remove HTML tags
            import re
            description = re.sub(r'<[^>]+>', ' ', description)
            description = re.sub(r'\s+', ' ', description).strip()

        # Tags as skills
        tags = data.get("tags", [])

        # Date
        date_posted = None
        epoch = data.get("epoch")
        if epoch:
            try:
                date_posted = datetime.fromtimestamp(int(epoch)).date()
            except (ValueError, TypeError, OSError):
                pass

        # URL
        slug = data.get("slug", "")
        url = data.get("url", f"https://remoteok.com/remote-jobs/{slug}")
        if not url or url == "https://remoteok.com/remote-jobs/":
            url = f"https://remoteok.com/remote-jobs/{data.get('id', '')}"

        # Apply URL (RemoteOK sometimes has a direct apply link)
        apply_url = data.get("apply_url", url)
        if not apply_url:
            apply_url = url

        return RawJob(
            company=company,
            role=position,
            location=location,
            description=description[:5000],
            application_url=apply_url,
            date_posted=date_posted,
            source=self.source_name,
            skills=tags if isinstance(tags, list) else [],
        )
