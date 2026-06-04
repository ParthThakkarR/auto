"""Cover letter generator — creates Short/Medium/Long variants.

Each variant is personalized using company, JD, and candidate profile.
Outputs to both text files and PDF.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.router import LLMRouter
from app.llm.prompts.templates import cover_letter_prompt
from app.models.generated_document import GeneratedDocument
from app.services.pdf_generator import PDFGenerator
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class CoverLetterGenerator:
    """Generate tailored cover letters in 3 lengths."""

    LENGTHS = ["short", "medium", "long"]

    def __init__(
        self,
        llm_router: LLMRouter,
        pdf_generator: PDFGenerator,
        output_dir: str = "./output/cover_letters",
    ):
        self.llm = llm_router
        self.pdf = pdf_generator
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def generate(
        self,
        candidate_name: str,
        company: str,
        role: str,
        job_description: str,
        matched_skills: list[str],
        projects: list[dict],
        length: str = "medium",
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> tuple[str, str]:
        """Generate a cover letter of specified length.

        Returns (content_text, file_path).
        """
        messages = cover_letter_prompt(
            candidate_name=candidate_name,
            company=company,
            role=role,
            job_description=job_description,
            matched_skills=matched_skills,
            projects=projects,
            length=length,
        )

        response = await self.llm.generate(
            task="coverletter",
            messages=messages,
            temperature=0.7,
            db_session=db_session,
            reference_type="job",
            reference_id=job_id,
        )

        content = response.content.strip()

        # Save text file
        safe_company = self._sanitize(company)
        safe_role = self._sanitize(role)
        text_path = self.output_dir / f"cl_{safe_company}_{safe_role}_{length}.txt"
        text_path.write_text(content, encoding="utf-8")

        # Save PDF
        pdf_path = str(self.output_dir / f"cl_{safe_company}_{safe_role}_{length}.pdf")
        self.pdf.generate_cover_letter_pdf(content, candidate_name, company, role, pdf_path)

        # Save to DB
        if db_session and job_id:
            doc = GeneratedDocument(
                job_id=job_id,
                doc_type=f"cover_letter_{length}",
                file_path=str(text_path),
                content_text=content,
                metadata={"length": length, "word_count": len(content.split())},
            )
            db_session.add(doc)

        logger.info(
            "cover_letter_generated",
            company=company,
            role=role,
            length=length,
            words=len(content.split()),
        )

        return content, str(text_path)

    async def generate_all(
        self,
        candidate_name: str,
        company: str,
        role: str,
        job_description: str,
        matched_skills: list[str],
        projects: list[dict],
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> dict[str, tuple[str, str]]:
        """Generate all three lengths. Returns {length: (content, path)}."""
        results = {}
        for length in self.LENGTHS:
            content, path = await self.generate(
                candidate_name=candidate_name,
                company=company,
                role=role,
                job_description=job_description,
                matched_skills=matched_skills,
                projects=projects,
                length=length,
                db_session=db_session,
                job_id=job_id,
            )
            results[length] = (content, path)
        return results

    @staticmethod
    def _sanitize(text: str) -> str:
        import re
        sanitized = re.sub(r'[^\w\s-]', '', text.lower().strip())
        return re.sub(r'[\s]+', '_', sanitized)[:50]
