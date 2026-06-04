"""Application tracker — manages application lifecycle and status transitions."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application import Application
from app.models.application_event import ApplicationEvent
from app.models.job import Job
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

# Valid status transitions
VALID_TRANSITIONS = {
    "Saved": ["Applied"],
    "Applied": ["OA", "Interview", "Rejected"],
    "OA": ["Interview", "Rejected"],
    "Interview": ["Offer", "Rejected"],
    "Rejected": [],
    "Offer": [],
}


class ApplicationTracker:
    """Track job applications with status management and audit logging."""

    async def create_application(
        self,
        session: AsyncSession,
        job_id: int,
        match_score: float,
        resume_version_id: int | None = None,
        cover_letter_path: str | None = None,
        recruiter_message_path: str | None = None,
    ) -> Application:
        """Create a new application record (status: Saved)."""
        # Check for existing application for this job
        existing = await session.execute(
            select(Application).where(Application.job_id == job_id)
        )
        if existing.scalar_one_or_none():
            logger.warning("application_already_exists", job_id=job_id)
            return existing.scalar_one_or_none()

        app = Application(
            job_id=job_id,
            match_score=match_score,
            resume_version_id=resume_version_id,
            cover_letter_path=cover_letter_path,
            recruiter_message_path=recruiter_message_path,
            status="Saved",
        )
        session.add(app)
        await session.flush()

        # Log initial event
        event = ApplicationEvent(
            application_id=app.id,
            old_status="New",
            new_status="Saved",
            notes="Application created",
        )
        session.add(event)

        logger.info("application_created", app_id=app.id, job_id=job_id)
        return app

    async def update_status(
        self,
        session: AsyncSession,
        application_id: int,
        new_status: str,
        notes: str = "",
    ) -> Application | None:
        """Update application status with validation and audit logging."""
        result = await session.execute(
            select(Application).where(Application.id == application_id)
        )
        app = result.scalar_one_or_none()

        if not app:
            logger.warning("application_not_found", app_id=application_id)
            return None

        old_status = app.status

        # Validate transition
        valid_next = VALID_TRANSITIONS.get(old_status, [])
        if new_status not in valid_next:
            logger.warning(
                "invalid_status_transition",
                app_id=application_id,
                from_status=old_status,
                to_status=new_status,
                valid=valid_next,
            )
            return None

        # Update
        app.status = new_status
        if new_status == "Applied" and not app.date_applied:
            app.date_applied = date.today()
        if notes:
            app.notes = notes

        # Audit log
        event = ApplicationEvent(
            application_id=app.id,
            old_status=old_status,
            new_status=new_status,
            notes=notes,
        )
        session.add(event)

        logger.info(
            "application_status_updated",
            app_id=application_id,
            from_status=old_status,
            to_status=new_status,
        )
        return app

    async def get_applications(
        self,
        session: AsyncSession,
        status: str | None = None,
        limit: int = 50,
    ) -> list[Application]:
        """Get applications, optionally filtered by status."""
        query = select(Application).order_by(Application.created_at.desc()).limit(limit)
        if status:
            query = query.where(Application.status == status)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def get_stats(self, session: AsyncSession) -> dict:
        """Get application statistics."""
        total = await session.execute(select(func.count(Application.id)))
        applied = await session.execute(
            select(func.count(Application.id)).where(Application.status == "Applied")
        )
        interviews = await session.execute(
            select(func.count(Application.id)).where(Application.status == "Interview")
        )
        offers = await session.execute(
            select(func.count(Application.id)).where(Application.status == "Offer")
        )
        rejected = await session.execute(
            select(func.count(Application.id)).where(Application.status == "Rejected")
        )

        total_count = total.scalar() or 0
        applied_count = applied.scalar() or 0
        interview_count = interviews.scalar() or 0

        return {
            "total": total_count,
            "applied": applied_count,
            "interviews": interview_count,
            "offers": offers.scalar() or 0,
            "rejected": rejected.scalar() or 0,
            "interview_rate": (
                round(interview_count / applied_count * 100, 1)
                if applied_count > 0 else 0.0
            ),
        }
