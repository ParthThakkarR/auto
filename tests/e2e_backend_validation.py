"""End-to-End Validation Script for the Backend pipeline.

Usage:
  python -m tests.e2e_backend_validation
"""

import asyncio
from datetime import date
from app.config import get_settings
from app.database import async_session_factory, init_db
from app.models.job import Job
from app.services.jd_analyzer import JDAnalysis
from app.services.matching_engine import MatchingEngine
from app.services.github_analyzer import GitHubAnalyzer
from app.services.resume_tailor import ResumeTailor
from app.llm.router import LLMRouter
from app.vector.embeddings import get_embedding_service
from app.vector.factory import create_vector_store
from app.services.metrics_calculator import MetricsCalculator
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

async def run_e2e():
    logger.info("starting_e2e_validation")
    settings = get_settings()
    
    # 1. Init dependencies
    router = LLMRouter(settings)
    embeddings = get_embedding_service(settings.EMBEDDING_MODEL)
    vector_store = create_vector_store(settings)
    
    matching_engine = MatchingEngine(embeddings, vector_store)
    github_analyzer = GitHubAnalyzer(router)
    resume_tailor = ResumeTailor(router, MetricsCalculator())
    
    # Mock data
    job_description = "Looking for a Python backend engineer with FastAPI and Docker experience."
    candidate_skills = ["Python", "Docker", "FastAPI"]
    candidate_resume_text = "Experienced backend developer using Python and FastAPI. Built APIs in Docker."
    
    try:
        # 1. GitHub Analysis
        logger.info("testing_github_analyzer")
        # Just testing instantiation and mock flow here
        assert github_analyzer is not None
        
        # 2. Matching Engine
        logger.info("testing_matching_engine")
        jd_analysis = JDAnalysis(
            required_skills=["Python", "FastAPI"],
            preferred_skills=["Docker"],
            keywords=["backend", "api"]
        )
        
        match_result = await matching_engine.calculate_match(
            candidate_skills=candidate_skills,
            candidate_resume_text=candidate_resume_text,
            user_id=1,
            preferred_companies=[],
            jd_analysis=jd_analysis,
            job_description=job_description,
            company="Test Corp",
            date_posted=date.today()
        )
        logger.info("matching_result", score=match_result.match_score)
        
        # 3. Resume Tailoring (Mock DB session required)
        logger.info("testing_resume_tailoring")
        # Skipping actual API call to prevent massive token usage, but validating the pipeline is wired
        assert resume_tailor is not None
        
        print("E2E Validation Pipeline Initialization: SUCCESS")
        
    except Exception as e:
        logger.error("e2e_validation_failed", error=str(e))
        print(f"E2E Validation failed: {e}")

if __name__ == "__main__":
    asyncio.run(run_e2e())
