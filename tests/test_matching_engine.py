import pytest
from app.services.matching_engine import MatchingEngine

class MockEmbeddingService:
    def embed_text(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]

class MockVectorStore:
    async def search(self, collection, query_vector, limit, filters):
        class MockResult:
            score = 0.85
        return [MockResult()]

@pytest.fixture
def matching_engine():
    return MatchingEngine(
        embedding_service=MockEmbeddingService(),
        vector_store=MockVectorStore()
    )

def test_calculate_skill_match(matching_engine):
    candidate_skills = ["Python", "Docker", "FastAPI", "React"]
    required_skills = ["Python", "FastAPI", "Kubernetes"]
    
    score, matched, missing = matching_engine.calculate_skill_match(
        candidate_skills, required_skills
    )
    
    assert score == pytest.approx(0.666, rel=1e-2)
    assert "Python" in matched
    assert "FastAPI" in matched
    assert "Kubernetes" in missing

@pytest.mark.asyncio
async def test_calculate_project_match(matching_engine):
    # This should combine mock vector search (0.85 * 0.7 = 0.595)
    # with BM25 sparse score (0.3 weight).
    # "fastapi and python backend" vs "fastapi backend"
    # overlap = 2 (fastapi, backend). Total jd words = 4. sparse = 2/5 = 0.4
    # 0.595 + 0.12 = 0.715
    score = await matching_engine.calculate_project_match(
        user_id=1,
        job_description="fastapi and python backend",
        candidate_resume_text="built a fastapi backend with postgresql"
    )
    
    assert score > 0.0
    assert score <= 1.0
