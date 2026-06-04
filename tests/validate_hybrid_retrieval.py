"""Validation script for Hybrid Retrieval (Dense + BM25 RRF).

Usage:
  python -m tests.validate_hybrid_retrieval
"""

import asyncio
from app.services.matching_engine import MatchingEngine
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class MockEmbeddingService:
    def embed_text(self, text: str) -> list[float]:
        return [0.1]

class MockVectorStore:
    async def search(self, collection, query_vector, limit, filters):
        class MockResult:
            score = 0.5  # Fixed dense score
        return [MockResult()]

async def run_test():
    logger.info("starting_hybrid_retrieval_validation")
    
    engine = MatchingEngine(
        embedding_service=MockEmbeddingService(),
        vector_store=MockVectorStore()
    )
    
    job_description = "We need strong kubernetes and docker skills."
    
    # Candidate 1: Missing lexical keywords entirely
    resume_1 = "I am a frontend developer using react."
    
    # Candidate 2: Contains exact lexical keywords
    resume_2 = "I use kubernetes and docker daily."
    
    score_1 = await engine.calculate_project_match(1, job_description, resume_1)
    score_2 = await engine.calculate_project_match(1, job_description, resume_2)
    
    logger.info("hybrid_scores", score_1=score_1, score_2=score_2)
    
    if score_2 > score_1:
        print(f"Hybrid Validation Passed! Lexical overlap boosted Candidate 2 ({score_2}) > Candidate 1 ({score_1})")
    else:
        print("Hybrid Validation Failed. Scores do not reflect lexical density.")

if __name__ == "__main__":
    asyncio.run(run_test())
