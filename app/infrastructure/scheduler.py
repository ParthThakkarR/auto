"""APScheduler configuration for cron jobs."""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)
scheduler = AsyncIOScheduler()

def _trigger_scrape():
    """Wrapper to trigger celery task from APScheduler."""
    try:
        from app.workers.tasks import task_scrape_jobs
        logger.info("cron_triggering_scrape_jobs")
        task_scrape_jobs.delay()
    except Exception as e:
        logger.warning("cron_scrape_trigger_failed", error=str(e))

def start_scheduler():
    """Start the APScheduler for daily and weekly jobs."""
    try:
        # Run scraper daily at 9 AM (configurable via settings in a full setup)
        scheduler.add_job(
            _trigger_scrape,
            'cron',
            hour=9,
            minute=0,
            id='daily_scraper'
        )
        
        scheduler.start()
        logger.info("scheduler_started")
    except Exception as e:
        logger.warning("scheduler_start_failed", error=str(e))

def stop_scheduler():
    """Stop the APScheduler."""
    try:
        scheduler.shutdown()
        logger.info("scheduler_stopped")
    except Exception as e:
        logger.warning("scheduler_stop_failed", error=str(e))

