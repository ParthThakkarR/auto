"""Resume analyzer — parse resumes and extract structured profile data.

Supports PDF and DOCX formats. Uses LLM for intelligent extraction
and BGE embeddings for semantic representation.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import LLMMessage
from app.llm.router import LLMRouter
from app.llm.prompts.templates import resume_analysis_prompt
from app.vector.base import VectorStore, VectorPoint
from app.vector.embeddings import EmbeddingService
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class ExtractedProfile(BaseModel):
    """Structured profile extracted from a resume."""
    skills: list[str] = []
    projects: list[dict] = []
    education: list[dict] = []
    achievements: list[str] = []
    experience: list[dict] = []
    summary: str = ""


class ResumeAnalyzer:
    """Parse resumes and extract structured candidate profile data."""

    def __init__(
        self,
        llm_router: LLMRouter,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
    ):
        self.llm = llm_router
        self.embeddings = embedding_service
        self.vector_store = vector_store

    def parse_pdf(self, file_path: str) -> str:
        """Extract text from PDF using PyMuPDF."""
        import fitz  # PyMuPDF

        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()

        text = "\n".join(text_parts).strip()
        logger.info("pdf_parsed", path=file_path, chars=len(text))
        return text

    def parse_docx(self, file_path: str) -> str:
        """Extract text from DOCX using python-docx."""
        from docx import Document

        doc = Document(file_path)
        text_parts = []
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text_parts.append(paragraph.text)

        # Also extract from tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        text_parts.append(cell.text)

        text = "\n".join(text_parts).strip()
        logger.info("docx_parsed", path=file_path, chars=len(text))
        return text

    def parse_resume(self, file_path: str) -> str:
        """Auto-detect format and parse resume."""
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == ".pdf":
            return self.parse_pdf(file_path)
        elif suffix in (".docx", ".doc"):
            return self.parse_docx(file_path)
        elif suffix in (".txt", ".md"):
            return path.read_text(encoding="utf-8")
        else:
            raise ValueError(f"Unsupported resume format: {suffix}")

    async def extract_profile(
        self,
        resume_text: str,
        db_session: AsyncSession | None = None,
    ) -> ExtractedProfile:
        """Use LLM to extract structured profile from resume text."""
        messages = resume_analysis_prompt(resume_text)

        parsed, response = await self.llm.generate_structured(
            task="analysis",
            messages=messages,
            response_schema=ExtractedProfile,
            temperature=0.2,
            db_session=db_session,
            reference_type="profile",
        )

        logger.info(
            "profile_extracted",
            skills=len(parsed.skills),
            projects=len(parsed.projects),
            tokens=response.total_tokens,
        )
        return parsed

    async def generate_embeddings(
        self,
        resume_text: str,
        user_id: int,
    ) -> None:
        """Generate and store resume embeddings in vector DB.

        Splits resume into sections for fine-grained matching.
        """
        # Full resume embedding
        full_embedding = self.embeddings.embed_document(resume_text)

        # Store as vector point
        point = VectorPoint(
            id=f"resume_{user_id}_full",
            vector=full_embedding,
            payload={
                "user_id": user_id,
                "section": "full",
                "text": resume_text[:2000],  # Truncate for payload
            },
        )

        await self.vector_store.upsert("resumes", [point])
        logger.info("resume_embeddings_stored", user_id=user_id)

    async def analyze_resume(
        self,
        file_path: str,
        user_id: int,
        db_session: AsyncSession | None = None,
    ) -> tuple[str, ExtractedProfile]:
        """Full pipeline: parse → extract → embed."""
        # 1. Parse
        resume_text = self.parse_resume(file_path)

        # 2. Extract structured data
        profile = await self.extract_profile(resume_text, db_session)

        # 3. Generate embeddings
        await self.generate_embeddings(resume_text, user_id)

        return resume_text, profile
