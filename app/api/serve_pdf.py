"""Serve PDF API — download tailored resumes."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from app.api.deps import get_current_user
from app.models.user_profile import UserProfile
from app.models.job import Job
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/resumes", tags=["Resumes"])


@router.get("/download/{job_id}")
async def download_tailored_resume(
    job_id: int,
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Download the tailored resume PDF for a specific job."""
    job = await session.scalar(select(Job).where(Job.id == job_id))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if not job.tailored_resume_path:
        raise HTTPException(status_code=404, detail="No tailored resume generated for this job yet")

    pdf_path = Path(job.tailored_resume_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Resume file not found on disk")

    # Generate a nice filename for download
    safe_company = "".join(c if c.isalnum() else "_" for c in job.company)
    safe_role = "".join(c if c.isalnum() else "_" for c in job.role)[:30]
    download_name = f"Resume_{safe_company}_{safe_role}.pdf"

    media_type = "application/pdf"
    if pdf_path.suffix == ".txt":
        media_type = "text/plain"
        download_name = download_name.replace(".pdf", ".txt")

    logger.info("resume_downloaded", job_id=job_id, user_id=current_user.id)

    return FileResponse(
        path=str(pdf_path),
        filename=download_name,
        media_type=media_type,
    )
