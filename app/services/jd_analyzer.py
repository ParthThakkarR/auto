"""JD analyzer — extract structured requirements with content-hash caching.

Caches analysis results keyed by SHA-256 of JD text.
If the same JD is encountered again, returns cached result instantly.
"""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.router import LLMRouter
from app.llm.prompts.templates import jd_analysis_prompt
from app.vector.base import VectorStore, VectorPoint
from app.vector.embeddings import EmbeddingService
from app.infrastructure.cache import jd_analysis_cache, content_hash
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class JDAnalysis(BaseModel):
    """Structured output from JD analysis."""
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    experience: str = ""
    experience_years: int = 0
    responsibilities: list[str] = []
    keywords: list[str] = []
    education_requirements: list[str] = []
    company_values: list[str] = []


class JDAnalyzer:
    """Analyze job descriptions and extract structured requirements."""

    def __init__(
        self,
        llm_router: LLMRouter,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
    ):
        self.llm = llm_router
        self.embeddings = embedding_service
        self.vector_store = vector_store

    async def analyze(
        self,
        description: str,
        job_id: int | None = None,
        db_session: AsyncSession | None = None,
    ) -> JDAnalysis:
        """Analyze a JD, using content-hash cache to skip redundant LLM calls.

        Cache lookup order:
        1. In-memory TTL cache (fastest)
        2. Database jd_analysis_cached column (persists across restarts)
        3. LLM call (slowest, costs tokens)
        """
        # Generate content hash for dedup
        hash_key = content_hash(description)

        # 1. Check in-memory cache
        cached = jd_analysis_cache.get(hash_key)
        if cached:
            logger.info("jd_analysis_cache_hit", source="memory", hash=hash_key[:12])
            return JDAnalysis.model_validate(cached)

        # 2. Check database cache (if job has cached analysis)
        if db_session and job_id:
            from app.models.job import Job
            result = await db_session.execute(
                select(Job.jd_analysis_cached).where(
                    Job.jd_content_hash == hash_key,
                    Job.jd_analysis_cached.isnot(None),
                )
            )
            db_cached = result.scalar_one_or_none()
            if db_cached:
                logger.info("jd_analysis_cache_hit", source="database", hash=hash_key[:12])
                jd_analysis_cache.set(hash_key, db_cached)
                return JDAnalysis.model_validate(db_cached)

        # 3. LLM call
        logger.info("jd_analysis_llm_call", hash=hash_key[:12])
        messages = jd_analysis_prompt(description)

        analysis, response = await self.llm.generate_structured(
            task="analysis",
            messages=messages,
            response_schema=JDAnalysis,
            temperature=0.2,
            db_session=db_session,
            reference_type="job",
            reference_id=job_id,
        )

        # Cache the result
        analysis_dict = analysis.model_dump()
        jd_analysis_cache.set(hash_key, analysis_dict)

        logger.info(
            "jd_analyzed",
            required_skills=len(analysis.required_skills),
            keywords=len(analysis.keywords),
            tokens=response.total_tokens,
        )

        return analysis

    async def store_jd_embedding(
        self,
        description: str,
        job_id: int,
        company: str,
        role: str,
        source: str,
    ) -> str:
        """Generate and store JD embedding in vector DB."""
        embedding = self.embeddings.embed_document(description)

        point_id = f"jd_{job_id}"
        point = VectorPoint(
            id=point_id,
            vector=embedding,
            payload={
                "job_id": job_id,
                "company": company,
                "role": role,
                "source": source,
                "text": description[:2000],
            },
        )

        await self.vector_store.upsert("job_descriptions", [point])
        logger.info("jd_embedding_stored", job_id=job_id)
        return point_id

    def get_content_hash(self, description: str) -> str:
        """Get content hash for a JD."""
        return content_hash(description)
