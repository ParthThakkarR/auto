"""Intelligent job filter — accepts/rejects jobs based on role and experience.

Uses fuzzy matching for role titles and regex + LLM fallback for experience parsing.
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from app.scrapers.base_scraper import RawJob
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class JobFilter:
    """Filter jobs based on role matching and experience requirements."""

    def __init__(
        self,
        accepted_roles: list[str],
        rejected_keywords: list[str],
        max_experience_years: int = 2,
        fuzzy_threshold: int = 70,
    ):
        self.accepted_roles = [r.lower() for r in accepted_roles]
        self.rejected_keywords = [k.lower() for k in rejected_keywords]
        self.max_experience_years = max_experience_years
        self.fuzzy_threshold = fuzzy_threshold

    def filter_jobs(self, jobs: list[RawJob]) -> list[RawJob]:
        """Filter a list of jobs, returning only accepted ones."""
        accepted = []
        for job in jobs:
            if self.should_accept(job):
                accepted.append(job)

        logger.info(
            "jobs_filtered",
            total=len(jobs),
            accepted=len(accepted),
            rejected=len(jobs) - len(accepted),
        )
        return accepted

    def should_accept(self, job: RawJob) -> bool:
        """Determine if a job should be accepted."""
        role_lower = job.role.lower()

        # Step 1: Reject by title keywords
        for keyword in self.rejected_keywords:
            if keyword in role_lower:
                logger.debug("job_rejected_keyword", role=job.role, keyword=keyword)
                return False

        # Step 2: Check role match (fuzzy)
        role_matched = False
        for accepted_role in self.accepted_roles:
            ratio = fuzz.partial_ratio(accepted_role, role_lower)
            token_ratio = fuzz.token_set_ratio(accepted_role, role_lower)
            best = max(ratio, token_ratio)

            if best >= self.fuzzy_threshold:
                role_matched = True
                break

        if not role_matched:
            logger.debug("job_rejected_role_mismatch", role=job.role)
            return False

        # Step 3: Check experience requirement
        if not self._check_experience(job):
            logger.debug("job_rejected_experience", role=job.role)
            return False

        return True

    def _check_experience(self, job: RawJob) -> bool:
        """Check if experience requirement is within acceptable range."""
        text = f"{job.experience_required} {job.description[:500]}".lower()

        # Look for experience patterns
        patterns = [
            r'(\d+)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)',
            r'experience\s*:?\s*(\d+)\+?\s*(?:years?|yrs?)',
            r'(\d+)\s*-\s*(\d+)\s*(?:years?|yrs?)',
            r'minimum\s+(\d+)\s*(?:years?|yrs?)',
            r'at\s+least\s+(\d+)\s*(?:years?|yrs?)',
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groups()
                # For range patterns like "3-5 years", use the minimum
                years = int(groups[0])
                if years > self.max_experience_years:
                    return False

        # Check for "entry level", "intern", "fresher" — always accept
        entry_keywords = ["entry level", "entry-level", "intern", "fresher", "graduate", "junior", "new grad"]
        if any(kw in text for kw in entry_keywords):
            return True

        return True  # Accept if no experience requirement found
