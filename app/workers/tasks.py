"""Celery tasks definition."""

import asyncio
from app.workers.celery_app import celery_app
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

@celery_app.task(name="tasks.scrape_jobs")
def task_scrape_jobs():
    """Run the job scraper orchestrator."""
    logger.info("celery_task_started", task="scrape_jobs")
    # To run async code in a sync Celery task, we use asyncio.run
    # In a full production environment, we'd setup a proper session manager here.
    async def run_orchestrator():
        from app.database import async_session_factory
        from app.scrapers.orchestrator import ScraperOrchestrator
        from app.config import get_static_config
        
        static_config = get_static_config()
        orchestrator = ScraperOrchestrator(static_config)
        
        # We need a db session to pass to orchestrator
        from app.database import async_session_factory, engine
        try:
            async with async_session_factory() as session:
                await orchestrator.run(session)
        finally:
            await engine.dispose()
    
    asyncio.run(run_orchestrator())
    logger.info("celery_task_completed", task="scrape_jobs")

@celery_app.task(name="tasks.auto_apply")
def task_auto_apply(job_id: int, user_id: int, test_mode: bool = True):
    """Run the auto-apply workflow using Playwright."""
    logger.info("celery_task_started", task="auto_apply", job_id=job_id)
    
    async def run_apply():
        from app.database import async_session_factory, engine
        from app.services.application_submitter import ApplicationSubmitter
        from app.models.job import Job
        from sqlalchemy import select
        
        try:
            async with async_session_factory() as session:
                # 1. Fetch Job
                job = await session.scalar(select(Job).where(Job.id == job_id))
                if not job or not job.application_url:
                    logger.error("auto_apply_failed", error="Job not found or missing URL")
                    return
                
                # In full implementation:
                # 2. Fetch User Profile (using user_id)
                # 3. Trigger Resume Tailoring & PDF Generation
                # 4. Pass the custom PDF to Playwright
                
                # Mocking User Data & PDF path for now
                first_name = "Parth"
                last_name = "User"
                email = "parth@example.com"
                phone = "123-456-7890"
                resume_pdf_path = "output/master_resume.pdf" # Replace with tailored PDF later
                
                # Ensure the mock PDF exists to avoid Playwright crashing
                import os
                if not os.path.exists(resume_pdf_path):
                    with open(resume_pdf_path, "w") as f:
                        f.write("Mock PDF Content")
                
                submitter = ApplicationSubmitter(test_mode=test_mode)
                result = await submitter.submit_greenhouse(
                    application_url=job.application_url,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    phone=phone,
                    resume_pdf_path=resume_pdf_path
                )
                logger.info("auto_apply_result", result=result)
        finally:
            await engine.dispose()

    asyncio.run(run_apply())
    logger.info("celery_task_completed", task="auto_apply")
