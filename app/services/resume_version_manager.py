"""Resume version manager — tracks every tailored resume with metrics.

Every generated resume is stored as a versioned record linking
to the job, with keyword/skill coverage for later analysis of
which resume versions lead to interviews.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.resume_version import ResumeVersion
from app.services.resume_tailor import TailoringResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class ResumeVersionManager:
    """Manage versioned tailored resumes."""

    def __init__(self, output_dir: str = "./output/tailored_resumes"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def create_version(
        self,
        session: AsyncSession,
        job_id: int,
        company: str,
        role: str,
        tailoring_result: TailoringResult,
        pdf_path: str,
    ) -> ResumeVersion:
        """Create a new resume version record."""

        # Get next version number for this job
        result = await session.execute(
            select(func.max(ResumeVersion.version_number)).where(
                ResumeVersion.job_id == job_id
            )
        )
        max_version = result.scalar_one_or_none() or 0
        next_version = max_version + 1

        version = ResumeVersion(
            job_id=job_id,
            company=company,
            role=role,
            version_number=next_version,
            resume_path=pdf_path,
            keyword_coverage=tailoring_result.metrics.keyword_coverage,
            skill_coverage=tailoring_result.metrics.skill_coverage,
            formatting_compliance=tailoring_result.metrics.formatting_compliance,
            missing_requirements=tailoring_result.metrics.missing_requirements,
            tailoring_changes={
                "changes": tailoring_result.tailored_resume.changes_made,
                "keywords_injected": tailoring_result.tailored_resume.keywords_injected,
            },
            hallucination_check=tailoring_result.hallucination_check.model_dump(),
        )

        session.add(version)
        await session.flush()

        logger.info(
            "resume_version_created",
            version_id=version.id,
            job_id=job_id,
            company=company,
            version=next_version,
            keyword_cov=f"{version.keyword_coverage:.1%}",
            skill_cov=f"{version.skill_coverage:.1%}",
        )

        return version

    def get_version_path(
        self,
        company: str,
        role: str,
        version: int,
    ) -> Path:
        """Generate the file path for a resume version."""
        safe_company = self._sanitize(company)
        safe_role = self._sanitize(role)
        dir_path = self.output_dir / f"{safe_company}_{safe_role}"
        dir_path.mkdir(parents=True, exist_ok=True)
        return dir_path / f"v{version}_resume.pdf"

    async def get_versions(
        self,
        session: AsyncSession,
        job_id: int,
    ) -> list[ResumeVersion]:
        """Get all versions for a job, ordered by version number."""
        result = await session.execute(
            select(ResumeVersion)
            .where(ResumeVersion.job_id == job_id)
            .order_by(ResumeVersion.version_number)
        )
        return list(result.scalars().all())

    async def get_latest_version(
        self,
        session: AsyncSession,
        job_id: int,
    ) -> ResumeVersion | None:
        """Get the latest resume version for a job."""
        result = await session.execute(
            select(ResumeVersion)
            .where(ResumeVersion.job_id == job_id)
            .order_by(ResumeVersion.version_number.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _sanitize(text: str) -> str:
        """Sanitize text for use in file paths."""
        import re
        sanitized = re.sub(r'[^\w\s-]', '', text.lower().strip())
        return re.sub(r'[\s]+', '_', sanitized)[:50]
