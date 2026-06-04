"""Scraper orchestrator — runs all enabled scrapers and deduplicates results."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.scrapers.base_scraper import BaseScraper, RawJob
from app.scrapers.greenhouse import GreenhouseScraper
from app.scrapers.lever import LeverScraper
from app.scrapers.yc_jobs import YCJobsScraper
from app.scrapers.remoteok import RemoteOKScraper
from app.scrapers.ashby import AshbyScraper
from app.scrapers.workable import WorkableScraper
from app.scrapers.linkedin import LinkedInScraper
from app.scrapers.naukri import NaukriScraper
from app.scrapers.indeed import IndeedScraper
from app.scrapers.job_filter import JobFilter
from app.models.job import Job
from app.config import StaticConfig
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

import json
import redis.asyncio as redis
from app.config import get_settings


class ScraperOrchestrator:
    """Coordinates all scrapers, filters, and deduplicates results."""

    def __init__(self, static_config: StaticConfig):
        self.config = static_config
        self.scrapers: list[BaseScraper] = []
        self.filter = JobFilter(
            accepted_roles=static_config.accepted_roles,
            rejected_keywords=static_config.rejected_title_keywords,
            max_experience_years=static_config.max_experience_years,
        )
        settings = get_settings()
        try:
            self._redis = redis.from_url(settings.CELERY_BROKER_URL)
        except Exception:
            self._redis = None
            logger.warning("redis_unavailable_for_scraper_logs")
        self._init_scrapers()

    async def _pub(self, message: str, **kwargs) -> None:
        """Publish a log message to Redis for the frontend."""
        logger.info("scraper_progress", message=message, **kwargs)
        if self._redis is None:
            return
        try:
            payload = json.dumps({"message": message, **kwargs})
            await self._redis.publish("channel:scraper_logs", payload)
        except Exception as e:
            logger.warning("redis_publish_failed", error=str(e))

    def _init_scrapers(self) -> None:
        """Initialize all scrapers based on config."""
        # Greenhouse
        if self.config.greenhouse_boards:
            self.scrapers.append(
                GreenhouseScraper(
                    board_tokens=self.config.greenhouse_boards,
                    user_agents=self.config.user_agents,
                )
            )

        # Lever
        if self.config.lever_boards:
            self.scrapers.append(
                LeverScraper(
                    company_slugs=self.config.lever_boards,
                    user_agents=self.config.user_agents,
                )
            )

        # YC Jobs
        self.scrapers.append(
            YCJobsScraper(user_agents=self.config.user_agents)
        )

        # RemoteOK
        self.scrapers.append(
            RemoteOKScraper(user_agents=self.config.user_agents)
        )

        # Ashby
        if self.config.ashby_boards:
            self.scrapers.append(
                AshbyScraper(
                    org_slugs=self.config.ashby_boards,
                    user_agents=self.config.user_agents,
                )
            )

        # Workable
        if self.config.workable_boards:
            self.scrapers.append(
                WorkableScraper(
                    company_slugs=self.config.workable_boards,
                    user_agents=self.config.user_agents,
                )
            )

        # LinkedIn
        self.scrapers.append(
            LinkedInScraper(
                search_roles=self.config.accepted_roles[:5],
                locations=self.config.linkedin_locations,
                user_agents=self.config.user_agents,
            )
        )

        # Naukri
        self.scrapers.append(
            NaukriScraper(
                search_roles=self.config.accepted_roles[:5],
                locations=self.config.naukri_locations,
                user_agents=self.config.user_agents,
            )
        )

        # Indeed
        self.scrapers.append(
            IndeedScraper(
                search_roles=self.config.accepted_roles[:3],
                locations=self.config.indeed_locations,
                user_agents=self.config.user_agents,
            )
        )

        logger.info("scrapers_initialized", count=len(self.scrapers))

    async def run(self, session: AsyncSession) -> list[Job]:
        """Run all scrapers → filter → deduplicate → save to DB."""
        await self._pub("Starting job scraping orchestrator...")

        # Step 1: Scrape from all sources
        await self._pub(f"Initializing {len(self.scrapers)} scrapers...")
        all_raw_jobs: list[RawJob] = []
        for scraper in self.scrapers:
            jobs = await scraper.safe_scrape()
            all_raw_jobs.extend(jobs)

        logger.info("total_raw_jobs_scraped", count=len(all_raw_jobs))
        await self._pub(f"Scraped {len(all_raw_jobs)} total raw jobs.")

        # Step 2: Filter
        await self._pub("Running smart job filter (removing Senior, Manager, Mismatched roles)...")
        filtered = self.filter.filter_jobs(all_raw_jobs)
        logger.info("jobs_after_filter", count=len(filtered))
        await self._pub(f"Kept {len(filtered)} jobs after filtering.")

        # Step 3: Deduplicate against existing DB records
        await self._pub("Checking database for duplicates...")
        new_jobs = await self._deduplicate(session, filtered)
        logger.info("new_jobs_after_dedup", count=len(new_jobs))
        await self._pub(f"Found {len(new_jobs)} completely new jobs.")

        # Step 4: Save to DB
        saved_jobs = []
        for raw_job in new_jobs:
            job = Job(
                company=raw_job.company,
                role=raw_job.role,
                location=raw_job.location,
                description=raw_job.description,
                application_url=raw_job.application_url,
                date_posted=raw_job.date_posted,
                source=raw_job.source,
                experience_required=raw_job.experience_required,
                is_active=True,
            )
            session.add(job)
            saved_jobs.append(job)

        await session.flush()

        logger.info("jobs_saved_to_db", count=len(saved_jobs))
        await self._pub(f"Successfully saved {len(saved_jobs)} jobs to the database.")
        await self._pub("Orchestrator finished. Done.")
        return saved_jobs

    async def _deduplicate(
        self,
        session: AsyncSession,
        jobs: list[RawJob],
    ) -> list[RawJob]:
        """Remove jobs that already exist in the database (by URL)."""
        if not jobs:
            return []

        urls = [j.application_url for j in jobs if j.application_url]
        if not urls:
            return jobs

        result = await session.execute(
            select(Job.application_url).where(Job.application_url.in_(urls))
        )
        existing_urls = set(result.scalars().all())

        new_jobs = [
            j for j in jobs
            if j.application_url and j.application_url not in existing_urls
        ]

        return new_jobs
