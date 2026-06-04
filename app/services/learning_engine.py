"""Learning recommendation engine — tracks skill gaps and generates learning paths.

Aggregates missing skills from all JD analyses, ranks by frequency × trend,
and generates actionable learning recommendations via LLM.
"""

from __future__ import annotations

from datetime import date, timedelta
from collections import Counter

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.skill_gap_log import SkillGapLog
from app.llm.router import LLMRouter
from app.llm.prompts.templates import learning_recommendation_prompt
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class LearningEngine:
    """Track skill gaps and generate learning recommendations."""

    def __init__(self, llm_router: LLMRouter):
        self.llm = llm_router

    async def log_missing_skills(
        self,
        session: AsyncSession,
        job_id: int,
        missing_skills: list[str],
    ) -> None:
        """Log missing skills from a job match analysis."""
        today = date.today()
        week_start = today - timedelta(days=today.weekday())  # Monday

        for skill in missing_skills:
            # Check if this skill was already logged this week
            existing = await session.execute(
                select(SkillGapLog).where(
                    SkillGapLog.skill_name == skill.lower().strip(),
                    SkillGapLog.week_start == week_start,
                )
            )
            record = existing.scalar_one_or_none()

            if record:
                record.frequency += 1
            else:
                log = SkillGapLog(
                    job_id=job_id,
                    skill_name=skill.lower().strip(),
                    category=self._categorize_skill(skill),
                    frequency=1,
                    week_start=week_start,
                )
                session.add(log)

    async def get_top_missing_skills(
        self,
        session: AsyncSession,
        weeks: int = 4,
        limit: int = 10,
    ) -> list[dict]:
        """Get most frequently missing skills over trailing N weeks."""
        cutoff = date.today() - timedelta(weeks=weeks)

        result = await session.execute(
            select(
                SkillGapLog.skill_name,
                func.sum(SkillGapLog.frequency).label("total_freq"),
                SkillGapLog.category,
            )
            .where(SkillGapLog.week_start >= cutoff)
            .group_by(SkillGapLog.skill_name, SkillGapLog.category)
            .order_by(func.sum(SkillGapLog.frequency).desc())
            .limit(limit)
        )

        skills = []
        for row in result.all():
            skills.append({
                "skill": row.skill_name,
                "frequency": row.total_freq,
                "category": row.category or "general",
                "trend": await self._calculate_trend(session, row.skill_name),
            })

        return skills

    async def _calculate_trend(
        self,
        session: AsyncSession,
        skill: str,
    ) -> str:
        """Calculate if a skill's demand is trending up, down, or stable."""
        today = date.today()
        two_weeks_ago = today - timedelta(weeks=2)
        four_weeks_ago = today - timedelta(weeks=4)

        # Recent frequency (last 2 weeks)
        recent = await session.execute(
            select(func.sum(SkillGapLog.frequency)).where(
                SkillGapLog.skill_name == skill,
                SkillGapLog.week_start >= two_weeks_ago,
            )
        )
        recent_freq = recent.scalar() or 0

        # Older frequency (2-4 weeks ago)
        older = await session.execute(
            select(func.sum(SkillGapLog.frequency)).where(
                SkillGapLog.skill_name == skill,
                SkillGapLog.week_start >= four_weeks_ago,
                SkillGapLog.week_start < two_weeks_ago,
            )
        )
        older_freq = older.scalar() or 0

        if recent_freq > older_freq * 1.3:
            return "trending_up"
        elif recent_freq < older_freq * 0.7:
            return "trending_down"
        return "stable"

    async def generate_recommendations(
        self,
        session: AsyncSession,
        db_session: AsyncSession | None = None,
    ) -> str:
        """Generate learning recommendations based on skill gap analysis."""
        top_skills = await self.get_top_missing_skills(session)

        if not top_skills:
            return "No skill gaps detected yet. Apply to more jobs to build data."

        messages = learning_recommendation_prompt(top_skills)

        response = await self.llm.generate(
            task="analysis",
            messages=messages,
            temperature=0.6,
            db_session=db_session,
        )

        logger.info("learning_recommendations_generated", skills_analyzed=len(top_skills))
        return response.content

    @staticmethod
    def _categorize_skill(skill: str) -> str:
        """Auto-categorize a skill based on known patterns."""
        skill_lower = skill.lower()

        categories = {
            "language": ["python", "java", "javascript", "typescript", "c++", "go", "rust", "r", "sql"],
            "framework": ["react", "django", "flask", "fastapi", "spring", "express", "next.js", "langchain", "llamaindex"],
            "ml_ai": ["tensorflow", "pytorch", "scikit-learn", "keras", "huggingface", "transformers", "rag", "llm", "nlp", "computer vision"],
            "cloud": ["aws", "gcp", "azure", "lambda", "ec2", "s3", "sagemaker"],
            "devops": ["docker", "kubernetes", "ci/cd", "jenkins", "github actions", "terraform"],
            "database": ["postgresql", "mongodb", "redis", "elasticsearch", "pinecone", "qdrant"],
            "tool": ["git", "linux", "kafka", "airflow", "mlflow", "wandb"],
        }

        for category, keywords in categories.items():
            if any(kw in skill_lower for kw in keywords):
                return category

        return "general"
