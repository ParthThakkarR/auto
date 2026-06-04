"""API routes for Jobs and Applications."""

from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException

from app.dependencies import (
    get_db_session,
    get_scraper_orchestrator,
    get_application_tracker,
    get_weekly_report,
)
from app.api.deps import get_current_user
from app.models.user_profile import UserProfile
from app.models.job import Job

router = APIRouter(tags=["Jobs"])

from app.infrastructure.logging import get_logger
logger = get_logger(__name__)

from app.workers.tasks import task_scrape_jobs, task_auto_apply

@router.post("/jobs/{job_id}/apply")
async def trigger_auto_apply(job_id: int, test_mode: bool = True, current_user: UserProfile = Depends(get_current_user)):
    """Trigger the Playwright auto-submitter for a specific job."""
    try:
        task_auto_apply.delay(job_id, current_user.id, test_mode)
        return {"status": "auto_apply_queued", "job_id": job_id, "test_mode": test_mode}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Task queue unavailable: {str(e)}")

@router.post("/jobs/scrape")
async def trigger_scrape(
    background_tasks: BackgroundTasks,
    current_user: UserProfile = Depends(get_current_user),
    session=Depends(get_db_session),
):
    """Trigger the scraper orchestrator to find new jobs (runs inline)."""
    from app.scrapers.orchestrator import ScraperOrchestrator
    from app.config import get_static_config

    async def _run_scraper():
        from app.database import async_session_factory, engine
        try:
            static_config = get_static_config()
            orchestrator = ScraperOrchestrator(static_config)
            async with async_session_factory() as db:
                await orchestrator.run(db)
                await db.commit()
        except Exception as e:
            logger.error("inline_scrape_failed", error=str(e))
        finally:
            await engine.dispose()

    import asyncio
    asyncio.ensure_future(_run_scraper())
    return {"status": "scraping_started"}
@router.get("/jobs")
async def get_jobs(
    skip: int = 0, 
    limit: int = 50, 
    session=Depends(get_db_session),
    current_user: UserProfile = Depends(get_current_user)
):
    """Retrieve all jobs from the database sorted by newest."""
    from sqlalchemy import select, desc
    
    # Query jobs
    result = await session.execute(
        select(Job)
        .order_by(desc(Job.created_at))
        .offset(skip)
        .limit(limit)
    )
    jobs = result.scalars().all()
    
    # Simple serialization
    return {
        "total_returned": len(jobs),
        "jobs": [
            {
                "id": j.id,
                "company": j.company,
                "role": j.role,
                "location": j.location,
                "date_posted": j.date_posted,
                "application_url": j.application_url,
                "source": j.source,
                "final_score": j.final_score,
                "skill_match_score": j.skill_match_score,
                "priority": j.priority,
                "matched_skills": j.matched_skills or [],
                "missing_skills": j.missing_skills or [],
                "tailoring_status": j.tailoring_status,
                "tailored_resume_path": j.tailored_resume_path,
                "created_at": j.created_at.isoformat() if j.created_at else None
            } for j in jobs
        ]
    }

from fastapi.responses import StreamingResponse
import redis.asyncio as redis
from app.config import get_settings
import json
import asyncio

@router.get("/jobs/stream-logs")
async def stream_scraper_logs(current_user: UserProfile = Depends(get_current_user)):
    """SSE endpoint to stream scraper logs from Redis to the frontend."""
    settings = get_settings()
    
    async def event_generator():
        try:
            redis_client = redis.from_url(settings.CELERY_BROKER_URL)
            pubsub = redis_client.pubsub()
            await pubsub.subscribe("channel:scraper_logs")
        except Exception:
            yield f'data: {json.dumps({"message": "⚠️ Live logging unavailable (Redis not running). Check server logs instead."})}\n\n'
            return

        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message["type"] == "message":
                    data = message["data"].decode("utf-8")
                    # Yield SSE formatted message
                    yield f"data: {data}\n\n"
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("channel:scraper_logs")
            await pubsub.close()
            await redis_client.aclose()
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@router.get("/applications/stats")
async def get_application_stats(
    tracker=Depends(get_application_tracker),
    session=Depends(get_db_session),
    current_user: UserProfile = Depends(get_current_user)
):
    """Get application statistics."""
    # In a full implementation, pass current_user.id to filter
    stats = await tracker.get_stats(session)
    return stats

@router.post("/analytics/report")
async def generate_weekly_report(
    report_gen=Depends(get_weekly_report),
    session=Depends(get_db_session),
    current_user: UserProfile = Depends(get_current_user)
):
    """Generate the weekly career report."""
    report = await report_gen.generate(session)
    return {"report": report}

from pydantic import BaseModel
class ResumeUploadRequest(BaseModel):
    resume_text: str
    job_description: str

@router.post("/workflows/test-tailoring")
async def test_business_flow(
    req: ResumeUploadRequest,
    current_user: UserProfile = Depends(get_current_user)
):
    """Smoke test endpoint: Resume Upload -> Matching -> Tailoring."""
    from app.services.matching_engine import MatchingEngine
    from app.services.resume_tailor import ResumeTailor
    from app.llm.router import LLMRouter
    from app.config import get_settings
    from app.vector.factory import create_vector_store
    from app.vector.embeddings import get_embedding_service
    from app.services.metrics_calculator import MetricsCalculator
    from app.services.jd_analyzer import JDAnalysis
    from datetime import date
    import asyncio

    settings = get_settings()
    router = LLMRouter(settings)
    
    # Mock services (vector store can fail if Qdrant isn't responding yet, but we rely on docker healthchecks)
    # We will just run the ResumeTailor part to prove LLM works.
    tailor = ResumeTailor(router, MetricsCalculator())
    
    try:
        # Mock JD Analysis
        jd = JDAnalysis(
            required_skills=["python"], 
            preferred_skills=["fastapi"], 
            keywords=["api"]
        )
        
        # Test Tailoring
        result = await tailor.tailor(
            resume_text=req.resume_text,
            job_description=req.job_description,
            jd_analysis=jd,
            matched_skills=["python"],
            missing_skills=["fastapi"],
            db_session=None
        )
        
        return {
            "status": "success",
            "tailored_resume": result.resume_text,
            "metrics": result.metrics
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
