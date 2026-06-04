"""Matching engine — 5-factor weighted scoring for job-resume matching.

Formula:
  Final Score = 40% Skill Match + 30% Project Match + 15% Resume Strength
              + 10% Job Freshness + 5% Company Preference

Freshness uses exponential decay at rate 0.03:
  Today = 1.0, 7 days = 0.81, 14 days = 0.66, 30 days = 0.41
"""

from __future__ import annotations

import math
from datetime import date
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.vector.base import VectorStore
from app.vector.embeddings import EmbeddingService
from app.services.jd_analyzer import JDAnalysis
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

# Default weights
WEIGHT_SKILL = 0.40
WEIGHT_PROJECT = 0.30
WEIGHT_RESUME_STRENGTH = 0.15
WEIGHT_FRESHNESS = 0.10
WEIGHT_COMPANY_PREF = 0.05

# Freshness decay rate (0.03 per user request — gentler than 0.1)
FRESHNESS_DECAY_RATE = 0.03


@dataclass
class MatchResult:
    """Full match result with score breakdown."""
    match_score: float = 0.0
    skill_match_score: float = 0.0
    project_match_score: float = 0.0
    resume_strength_score: float = 0.0
    freshness_score: float = 0.0
    company_pref_score: float = 0.0
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    priority: str = "low"


class MatchingEngine:
    """Calculate weighted match scores between candidate profile and jobs."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        decay_rate: float = FRESHNESS_DECAY_RATE,
    ):
        self.embeddings = embedding_service
        self.vector_store = vector_store
        self.decay_rate = decay_rate

    def calculate_skill_match(
        self,
        candidate_skills: list[str],
        required_skills: list[str],
        preferred_skills: list[str] | None = None,
    ) -> tuple[float, list[str], list[str]]:
        """Calculate skill match using fuzzy matching.

        Returns (score, matched_skills, missing_skills).
        Uses Jaccard-like scoring with fuzzy string matching.
        """
        if not required_skills:
            return 1.0, [], []

        candidate_lower = [s.lower().strip() for s in candidate_skills]
        matched = []
        missing = []

        all_required = list(required_skills)
        if preferred_skills:
            all_required.extend(preferred_skills)

        for skill in required_skills:
            skill_lower = skill.lower().strip()
            # Exact match first
            if skill_lower in candidate_lower:
                matched.append(skill)
                continue

            # Fuzzy match (threshold: 80)
            best_ratio = 0
            for cs in candidate_lower:
                ratio = fuzz.ratio(skill_lower, cs)
                partial = fuzz.partial_ratio(skill_lower, cs)
                best_ratio = max(best_ratio, ratio, partial)

            if best_ratio >= 80:
                matched.append(skill)
            else:
                missing.append(skill)

        score = len(matched) / len(required_skills) if required_skills else 0.0
        return min(score, 1.0), matched, missing

    async def calculate_project_match(
        self,
        user_id: int,
        job_description: str,
        candidate_resume_text: str = "",
    ) -> float:
        """Calculate project relevance via semantic similarity + BM25 Hybrid.

        Compares JD embedding against stored resume embedding using RRF.
        """
        try:
            # Generate query embedding for the JD
            jd_embedding = self.embeddings.embed_text(job_description[:1000])

            from app.vector.hybrid import HybridSearchEngine
            hybrid_engine = HybridSearchEngine(self.vector_store)
            
            # For a proper BM25 search we need to pass a dict of {id: text}
            # We are scoring the candidate's single resume against the JD
            # Wait, the HybridSearchEngine takes query_text, query_vector, documents.
            # We are using the job description as the query.
            # The documents are the candidate's resume(s).
            # We query the DB for the resume chunks, but since we already have
            # candidate_resume_text here, we can pass it directly to BM25.
            documents = {str(user_id): candidate_resume_text}
            
            results = await hybrid_engine.search(
                collection="resumes",
                query_text=job_description,
                query_vector=jd_embedding,
                documents=documents,
                limit=1,
                filters={"user_id": user_id},
                alpha=0.7
            )

            if not results:
                return 0.3
            
            return round(min(results[0].score, 1.0), 2)

        except Exception as e:
            logger.warning("project_match_fallback", error=str(e))
            return 0.3

    def calculate_resume_strength(
        self,
        resume_text: str,
        jd_keywords: list[str],
        required_skills: list[str],
    ) -> float:
        """Calculate how well the raw resume text fits the JD.

        Combines keyword presence and skill mention density.
        """
        if not resume_text:
            return 0.0

        resume_lower = resume_text.lower()
        total_items = len(jd_keywords) + len(required_skills)
        if total_items == 0:
            return 0.5

        found = 0
        for keyword in jd_keywords:
            if keyword.lower() in resume_lower:
                found += 1
        for skill in required_skills:
            if skill.lower() in resume_lower:
                found += 1

        return min(found / total_items, 1.0)

    def calculate_freshness(
        self,
        date_posted: date | None,
    ) -> float:
        """Calculate job freshness using exponential decay.

        Score = exp(-0.03 * days_since_posted)
        Today = 1.0, 7d = 0.81, 14d = 0.66, 30d = 0.41, 60d = 0.17
        """
        if date_posted is None:
            return 0.5  # Unknown date gets middle score

        days_old = (date.today() - date_posted).days
        if days_old < 0:
            days_old = 0  # Future-dated job

        return math.exp(-self.decay_rate * days_old)

    def calculate_company_preference(
        self,
        company: str,
        preferred_companies: list[str],
    ) -> float:
        """Score based on whether the company is in user preferences."""
        if not preferred_companies:
            return 0.5  # Neutral if no preferences set

        company_lower = company.lower().strip()
        for pref in preferred_companies:
            if pref.lower().strip() in company_lower or company_lower in pref.lower().strip():
                return 1.0

        return 0.3  # Non-preferred but not penalized heavily

    async def calculate_match(
        self,
        candidate_skills: list[str],
        candidate_resume_text: str,
        user_id: int,
        preferred_companies: list[str],
        jd_analysis: JDAnalysis,
        job_description: str,
        company: str,
        date_posted: date | None,
    ) -> MatchResult:
        """Calculate the full 5-factor match score."""

        # 1. Skill Match (40%)
        skill_score, matched, missing = self.calculate_skill_match(
            candidate_skills,
            jd_analysis.required_skills,
            jd_analysis.preferred_skills,
        )

        # 2. Project Match (30%)
        project_score = await self.calculate_project_match(
            user_id, job_description, candidate_resume_text
        )

        # 3. Resume Strength (15%)
        resume_strength = self.calculate_resume_strength(
            candidate_resume_text,
            jd_analysis.keywords,
            jd_analysis.required_skills,
        )

        # 4. Freshness (10%)
        freshness = self.calculate_freshness(date_posted)

        # 5. Company Preference (5%)
        company_pref = self.calculate_company_preference(company, preferred_companies)

        # Weighted sum → 0-100 scale
        final_score = (
            WEIGHT_SKILL * skill_score
            + WEIGHT_PROJECT * project_score
            + WEIGHT_RESUME_STRENGTH * resume_strength
            + WEIGHT_FRESHNESS * freshness
            + WEIGHT_COMPANY_PREF * company_pref
        ) * 100

        final_score = round(min(max(final_score, 0.0), 100.0), 1)

        # Priority classification
        if final_score > 80:
            priority = "high"
        elif final_score >= 60:
            priority = "medium"
        else:
            priority = "low"

        # Generate recommendations for missing skills
        recommendations = []
        if missing:
            top_missing = missing[:3]
            recommendations.append(
                f"Consider adding projects using: {', '.join(top_missing)}"
            )
        if freshness < 0.5:
            recommendations.append("This job may be old — verify it's still open")

        result = MatchResult(
            match_score=final_score,
            skill_match_score=round(skill_score * 100, 1),
            project_match_score=round(project_score * 100, 1),
            resume_strength_score=round(resume_strength * 100, 1),
            freshness_score=round(freshness * 100, 1),
            company_pref_score=round(company_pref * 100, 1),
            matched_skills=matched,
            missing_skills=missing,
            recommendations=recommendations,
            priority=priority,
        )

        logger.info(
            "match_calculated",
            company=company,
            score=final_score,
            priority=priority,
            matched=len(matched),
            missing=len(missing),
        )

        return result

    @staticmethod
    def classify_priority(score: float) -> str:
        """Classify match score into priority bucket."""
        if score > 80:
            return "high"
        elif score >= 60:
            return "medium"
        return "low"
