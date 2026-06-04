"""Recruiter discovery service — identifies recruiters/hiring managers.

Runs as a non-blocking background task. For every discovered job:
1. Extract recruiter hints from JD text (via LLM)
2. Store discovered contacts in the recruiters table
3. Generate outreach messages asynchronously
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.router import LLMRouter
from app.llm.prompts.templates import recruiter_discovery_prompt
from app.models.recruiter import Recruiter
from app.infrastructure.logging import get_logger
from app.infrastructure.background import background_tasks

logger = get_logger(__name__)


class RecruiterDiscoveryResult:
    """Parsed result from recruiter discovery."""
    def __init__(self, contacts: list[dict] = None, team_info: str = "", hiring_signals: list[str] = None):
        self.contacts = contacts or []
        self.team_info = team_info
        self.hiring_signals = hiring_signals or []


class RecruiterDiscoveryService:
    """Discover and store recruiter information for companies."""

    def __init__(self, llm_router: LLMRouter):
        self.llm = llm_router

    async def discover_for_job(
        self,
        company: str,
        job_description: str,
        job_id: int,
        db_session: AsyncSession,
    ) -> list[Recruiter]:
        """Discover recruiters from a JD (called as background task).

        Non-blocking — submitted via BackgroundTaskManager.
        """
        # Check if we already have recruiters for this company
        existing = await db_session.execute(
            select(Recruiter).where(Recruiter.company == company)
        )
        existing_recruiters = list(existing.scalars().all())

        if existing_recruiters:
            logger.info(
                "recruiters_already_known",
                company=company,
                count=len(existing_recruiters),
            )
            return existing_recruiters

        # Use LLM to extract recruiter hints from JD
        try:
            messages = recruiter_discovery_prompt(company, job_description)
            response = await self.llm.generate(
                task="analysis",
                messages=messages,
                temperature=0.3,
                max_tokens=1000,
                db_session=db_session,
                reference_type="job",
                reference_id=job_id,
            )

            # Parse response
            import json
            try:
                data = json.loads(response.content)
            except json.JSONDecodeError:
                logger.warning("recruiter_discovery_parse_failed", company=company)
                return []

            contacts = data.get("contacts", [])
            new_recruiters = []

            for contact in contacts:
                if not contact.get("name"):
                    continue

                recruiter = Recruiter(
                    name=contact["name"],
                    company=company,
                    title=contact.get("title", ""),
                    linkedin_url=contact.get("linkedin_hint", ""),
                    email=contact.get("email", ""),
                    source="jd_extraction",
                )
                db_session.add(recruiter)
                new_recruiters.append(recruiter)

            await db_session.flush()

            logger.info(
                "recruiters_discovered",
                company=company,
                count=len(new_recruiters),
            )

            return new_recruiters

        except Exception as e:
            logger.error("recruiter_discovery_failed", company=company, error=str(e))
            return []

    def submit_discovery(
        self,
        company: str,
        job_description: str,
        job_id: int,
        db_session: AsyncSession,
    ) -> None:
        """Submit recruiter discovery as a non-blocking background task."""
        task_name = f"recruiter_discovery_{company}_{job_id}"
        background_tasks.submit(
            name=task_name,
            coro=self.discover_for_job(company, job_description, job_id, db_session),
        )
        logger.info("recruiter_discovery_submitted", company=company, job_id=job_id)

    async def add_manual_recruiter(
        self,
        session: AsyncSession,
        name: str,
        company: str,
        title: str = "",
        linkedin_url: str = "",
        email: str = "",
    ) -> Recruiter:
        """Manually add a recruiter to the database."""
        recruiter = Recruiter(
            name=name,
            company=company,
            title=title,
            linkedin_url=linkedin_url,
            email=email,
            source="manual",
        )
        session.add(recruiter)
        await session.flush()
        logger.info("recruiter_added_manually", name=name, company=company)
        return recruiter

    async def get_recruiters_for_company(
        self,
        session: AsyncSession,
        company: str,
    ) -> list[Recruiter]:
        """Get all known recruiters for a company."""
        result = await session.execute(
            select(Recruiter).where(Recruiter.company == company)
        )
        return list(result.scalars().all())
