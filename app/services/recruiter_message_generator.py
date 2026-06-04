"""Recruiter message generator — LinkedIn DMs and cold emails."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.router import LLMRouter
from app.llm.prompts.templates import recruiter_linkedin_prompt, recruiter_email_prompt
from app.models.generated_document import GeneratedDocument
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class RecruiterMessageGenerator:
    """Generate personalized recruiter outreach messages."""

    def __init__(
        self,
        llm_router: LLMRouter,
        output_dir: str = "./output/recruiter_messages",
    ):
        self.llm = llm_router
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def generate_linkedin_dm(
        self,
        candidate_name: str,
        recruiter_name: str,
        company: str,
        role: str,
        top_skill: str,
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> tuple[str, str]:
        """Generate LinkedIn DM (≤300 characters). Returns (content, path)."""
        messages = recruiter_linkedin_prompt(
            candidate_name, recruiter_name, company, role, top_skill
        )

        response = await self.llm.generate(
            task="recruiter",
            messages=messages,
            temperature=0.7,
            max_tokens=200,
            db_session=db_session,
            reference_type="job",
            reference_id=job_id,
        )

        content = response.content.strip()
        # Enforce 300 char limit
        if len(content) > 300:
            content = content[:297] + "..."

        safe = self._sanitize(f"{company}_{role}")
        path = self.output_dir / f"linkedin_{safe}.txt"
        path.write_text(content, encoding="utf-8")

        if db_session and job_id:
            doc = GeneratedDocument(
                job_id=job_id,
                doc_type="recruiter_linkedin",
                file_path=str(path),
                content_text=content,
                metadata={"recruiter": recruiter_name, "chars": len(content)},
            )
            db_session.add(doc)

        logger.info("linkedin_dm_generated", company=company, chars=len(content))
        return content, str(path)

    async def generate_email(
        self,
        candidate_name: str,
        recruiter_name: str,
        company: str,
        role: str,
        matched_skills: list[str],
        portfolio_url: str = "",
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> tuple[str, str]:
        """Generate cold email (≤150 words). Returns (content, path)."""
        messages = recruiter_email_prompt(
            candidate_name, recruiter_name, company, role,
            matched_skills, portfolio_url,
        )

        response = await self.llm.generate(
            task="recruiter",
            messages=messages,
            temperature=0.7,
            max_tokens=500,
            db_session=db_session,
            reference_type="job",
            reference_id=job_id,
        )

        content = response.content.strip()

        safe = self._sanitize(f"{company}_{role}")
        path = self.output_dir / f"email_{safe}.txt"
        path.write_text(content, encoding="utf-8")

        if db_session and job_id:
            doc = GeneratedDocument(
                job_id=job_id,
                doc_type="recruiter_email",
                file_path=str(path),
                content_text=content,
                metadata={"recruiter": recruiter_name, "words": len(content.split())},
            )
            db_session.add(doc)

        logger.info("email_generated", company=company, words=len(content.split()))
        return content, str(path)

    async def generate_all(
        self,
        candidate_name: str,
        recruiter_name: str,
        company: str,
        role: str,
        matched_skills: list[str],
        top_skill: str = "",
        portfolio_url: str = "",
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> dict[str, tuple[str, str]]:
        """Generate both LinkedIn DM and email."""
        if not top_skill and matched_skills:
            top_skill = matched_skills[0]

        linkedin = await self.generate_linkedin_dm(
            candidate_name, recruiter_name, company, role, top_skill,
            db_session, job_id,
        )
        email = await self.generate_email(
            candidate_name, recruiter_name, company, role,
            matched_skills, portfolio_url, db_session, job_id,
        )
        return {"linkedin": linkedin, "email": email}

    @staticmethod
    def _sanitize(text: str) -> str:
        import re
        sanitized = re.sub(r'[^\w\s-]', '', text.lower().strip())
        return re.sub(r'[\s]+', '_', sanitized)[:50]
