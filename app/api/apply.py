"""Apply API — Resume tailoring pipeline for single and bulk jobs.

Runs inline (not via Celery) and publishes progress to Redis SSE channel.
Pipeline: JD Analysis → Skill Match → LLM Tailor → Hallucination Check → PDF Gen → Score Save
"""

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

import redis.asyncio as aioredis

from app.dependencies import get_db_session, container
from app.api.deps import get_current_user
from app.models.user_profile import UserProfile
from app.models.job import Job
from app.models.application import Application
from app.config import get_settings, get_static_config
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["Apply"])


class BulkTailorRequest(BaseModel):
    job_ids: list[int]


class TailorResponse(BaseModel):
    status: str
    message: str
    job_id: int | None = None
    score: float | None = None
    pdf_path: str | None = None


async def _pub(redis_client, message: str, **kwargs) -> None:
    """Publish progress message to SSE channel."""
    logger.info("tailor_progress", message=message)
    if redis_client is None:
        return
    try:
        payload = json.dumps({"message": message, **kwargs})
        await redis_client.publish("channel:scraper_logs", payload)
    except Exception:
        pass


async def _tailor_single_job(
    job: Job,
    user: UserProfile,
    session: AsyncSession,
    redis_client,
) -> dict:
    """Run the full tailoring pipeline for a single job.
    
    Pipeline:
    1. Analyze JD via LLM
    2. Calculate skill match score  
    3. Tailor resume via LLM
    4. Hallucination detection
    5. Generate ATS PDF
    6. Save results to DB
    """
    from app.services.jd_analyzer import JDAnalysis

    job_label = f"Job #{job.id} ({job.role} @ {job.company})"

    try:
        # Mark as processing
        job.tailoring_status = "processing"
        session.add(job)
        await session.flush()

        await _pub(redis_client, f"🚀 Starting tailoring for {job_label}...")

        # === Step 1: Analyze JD ===
        await _pub(redis_client, f"📋 Analyzing job description...")

        if job.description and len(job.description) > 50:
            try:
                jd_analyzer = container.jd_analyzer
                jd_analysis = await jd_analyzer.analyze(
                    description=job.description,
                    job_id=job.id,
                    db_session=session,
                )
                # Cache the analysis on the job
                job.skills_required = jd_analysis.required_skills
                job.skills_preferred = jd_analysis.preferred_skills
                job.keywords = jd_analysis.keywords

                await _pub(
                    redis_client,
                    f"   Found {len(jd_analysis.required_skills)} required skills, "
                    f"{len(jd_analysis.preferred_skills)} preferred, "
                    f"{len(jd_analysis.keywords)} keywords"
                )
            except Exception as e:
                logger.warning("jd_analysis_failed", job_id=job.id, error=str(e))
                jd_analysis = JDAnalysis(
                    required_skills=job.skills_required or [],
                    preferred_skills=job.skills_preferred or [],
                    keywords=job.keywords or [],
                )
                await _pub(redis_client, f"   ⚠️ JD analysis failed, using cached data: {str(e)[:80]}")
        else:
            jd_analysis = JDAnalysis(
                required_skills=job.skills_required or [],
                preferred_skills=job.skills_preferred or [],
                keywords=job.keywords or [],
            )
            await _pub(redis_client, f"   ℹ️ No detailed JD available, using basic analysis")

        # === Step 2: Calculate skill match ===
        await _pub(redis_client, f"🎯 Calculating skill match...")

        candidate_skills = user.skills or []
        matching_engine = container.matching_engine

        skill_score, matched_skills, missing_skills = matching_engine.calculate_skill_match(
            candidate_skills=candidate_skills,
            required_skills=jd_analysis.required_skills,
            preferred_skills=jd_analysis.preferred_skills,
        )

        await _pub(
            redis_client,
            f"   Skill Match: {len(matched_skills)}/{len(jd_analysis.required_skills)} "
            f"({', '.join(matched_skills[:5])}{'...' if len(matched_skills) > 5 else ''})"
        )
        if missing_skills:
            await _pub(redis_client, f"   Missing: {', '.join(missing_skills[:5])}")

        # Calculate freshness
        freshness = matching_engine.calculate_freshness(job.date_posted)

        # Calculate resume strength
        resume_strength = matching_engine.calculate_resume_strength(
            user.resume_text or "",
            jd_analysis.keywords,
            jd_analysis.required_skills,
        )

        # Simple composite score (simplified — no vector DB needed)
        final_score = round(
            (0.40 * skill_score + 0.30 * 0.5 + 0.15 * resume_strength + 0.10 * freshness + 0.05 * 0.5) * 100,
            1
        )
        final_score = min(max(final_score, 0), 100)

        priority = "high" if final_score > 70 else ("medium" if final_score >= 50 else "low")

        # Save scores to job
        job.final_score = final_score
        job.skill_match_score = round(skill_score * 100, 1)
        job.freshness_score = round(freshness * 100, 1)
        job.resume_strength_score = round(resume_strength * 100, 1)
        job.matched_skills = matched_skills
        job.missing_skills = missing_skills
        job.priority = priority

        await _pub(
            redis_client,
            f"   📊 Match Score: {final_score}/100 ({priority.upper()} priority)"
        )

        # === Step 3: Tailor resume ===
        await _pub(redis_client, f"✍️ Tailoring resume via LLM...")

        try:
            resume_tailor = container.resume_tailor
            tailoring_result = await resume_tailor.tailor(
                resume_text=user.resume_text or "",
                job_description=job.description or job.role,
                jd_analysis=jd_analysis,
                matched_skills=matched_skills,
                missing_skills=missing_skills,
                github_url=user.github_url,
                db_session=session,
                job_id=job.id,
            )

            # Hallucination check result
            hc = tailoring_result.hallucination_check
            hc_status = "PASSED ✅" if hc.passed else f"FLAGGED ⚠️ ({len(hc.flags)} issues)"
            await _pub(redis_client, f"   Hallucination check: {hc_status}")

        except Exception as e:
            logger.error("tailoring_failed", job_id=job.id, error=str(e))
            await _pub(redis_client, f"   ⚠️ LLM tailoring failed: {str(e)[:100]}")
            
            # Generate fallback PDF using original resume text
            settings = get_settings()
            output_dir = Path(settings.OUTPUT_DIR) / "tailored_resumes"
            output_dir.mkdir(parents=True, exist_ok=True)
            
            safe_company = "".join(c if c.isalnum() else "_" for c in job.company.lower())
            safe_role = "".join(c if c.isalnum() else "_" for c in job.role.lower())[:30]
            pdf_filename = f"job_{job.id}_{safe_company}_{safe_role}_fallback.pdf"
            pdf_path = str(output_dir / pdf_filename)
            
            # Create a simple PDF for the plain text resume
            html = f"""
            <html>
            <head><style>body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10pt; white-space: pre-wrap; }}</style></head>
            <body><h2>{user.name} (Fallback Resume)</h2><p>{user.resume_text or ''}</p></body>
            </html>
            """
            from xhtml2pdf import pisa
            with open(pdf_path, "w+b") as result_file:
                pisa.CreatePDF(html, dest=result_file)
            
            await _pub(redis_client, f"   Saved as fallback PDF: {pdf_filename}")
            
            job.tailoring_status = "failed"
            job.tailored_resume_path = pdf_path
            await session.commit()
            
            return {
                "status": "error",
                "job_id": job.id,
                "message": "LLM tailoring failed",
                "score": final_score,
            }

        # === Step 4: Generate PDF ===
        await _pub(redis_client, f"📄 Generating ATS-optimized PDF...")

        settings = get_settings()
        output_dir = Path(settings.OUTPUT_DIR) / "tailored_resumes"
        output_dir.mkdir(parents=True, exist_ok=True)

        safe_company = "".join(c if c.isalnum() else "_" for c in job.company.lower())
        safe_role = "".join(c if c.isalnum() else "_" for c in job.role.lower())[:30]
        pdf_filename = f"job_{job.id}_{safe_company}_{safe_role}.pdf"
        pdf_path = str(output_dir / pdf_filename)

        try:
            pdf_gen = container.pdf_generator
            pdf_gen.generate_resume_pdf(
                tailored=tailoring_result.tailored_resume,
                candidate_name=user.name,
                candidate_email=user.email,
                candidate_phone=user.phone or "",
                github_url=user.github_url or "",
                linkedin_url=user.linkedin_url or "",
                portfolio_url=user.portfolio_url or "",
                output_path=pdf_path,
            )
            await _pub(redis_client, f"   PDF saved: {pdf_filename}")
        except Exception as e:
            logger.error("pdf_generation_failed", job_id=job.id, error=str(e))
            await _pub(redis_client, f"   ⚠️ PDF generation failed: {str(e)[:80]}")
            # Save as plain text fallback
            txt_path = str(output_dir / pdf_filename.replace(".pdf", ".txt"))
            Path(txt_path).write_text(tailoring_result.resume_text, encoding="utf-8")
            pdf_path = txt_path
            await _pub(redis_client, f"   Saved as text fallback: {txt_path}")

        # === Step 5: Save to DB ===
        job.tailored_resume_path = pdf_path
        job.tailoring_status = "done"
        session.add(job)

        # Create Application record
        application = Application(
            job_id=job.id,
            match_score=final_score,
            status="Tailored",
        )
        session.add(application)
        await session.flush()
        await session.commit()

        await _pub(redis_client, f"✅ {job_label} — Score: {final_score}, Priority: {priority.upper()}")

        return {
            "status": "success",
            "job_id": job.id,
            "score": final_score,
            "priority": priority,
            "pdf_path": pdf_path,
        }

    except Exception as e:
        job.tailoring_status = "failed"
        session.add(job)
        await session.flush()
        logger.error("tailor_pipeline_failed", job_id=job.id, error=str(e))
        await _pub(redis_client, f"❌ Failed for {job_label}: {str(e)[:100]}")
        return {"status": "error", "job_id": job.id, "error": str(e)}


@router.post("/jobs/{job_id}/tailor", response_model=TailorResponse)
async def tailor_single_job(
    job_id: int,
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Tailor resume for a single job and generate PDF."""
    if not current_user.resume_text:
        raise HTTPException(status_code=400, detail="Upload your master resume first on the Resumes page")

    job = await session.scalar(select(Job).where(Job.id == job_id))
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    settings = get_settings()
    try:
        redis_client = aioredis.from_url(settings.CELERY_BROKER_URL)
    except Exception:
        redis_client = None

    try:
        result = await _tailor_single_job(job, current_user, session, redis_client)
        await session.commit()

        return TailorResponse(
            status=result.get("status", "error"),
            message=f"Tailoring complete for {job.role} @ {job.company}",
            job_id=job.id,
            score=result.get("score"),
            pdf_path=result.get("pdf_path"),
        )
    finally:
        if redis_client:
            await redis_client.aclose()


@router.post("/jobs/bulk-tailor")
async def bulk_tailor_jobs(
    request: BulkTailorRequest,
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Tailor resumes for multiple jobs. Runs inline and streams progress via SSE."""
    if not current_user.resume_text:
        raise HTTPException(status_code=400, detail="Upload your master resume first on the Resumes page")

    if not request.job_ids:
        raise HTTPException(status_code=400, detail="No job IDs provided")

    if len(request.job_ids) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 jobs per batch")

    # Fetch all jobs
    result = await session.execute(
        select(Job).where(Job.id.in_(request.job_ids))
    )
    jobs = list(result.scalars().all())

    if not jobs:
        raise HTTPException(status_code=404, detail="No jobs found")

    settings = get_settings()
    try:
        redis_client = aioredis.from_url(settings.CELERY_BROKER_URL)
    except Exception:
        redis_client = None

    # Run inline as background task (like the scraper)
    async def _run_bulk():
        from app.database import async_session_factory, engine
        try:
            async with async_session_factory() as bulk_session:
                await _pub(redis_client, f"🚀 Starting bulk tailoring for {len(jobs)} jobs...")

                results = []
                for i, job in enumerate(jobs, 1):
                    # Re-fetch job in this session
                    fresh_job = await bulk_session.scalar(select(Job).where(Job.id == job.id))
                    if not fresh_job:
                        continue

                    await _pub(redis_client, f"\n{'='*50}")
                    await _pub(redis_client, f"📌 Job {i}/{len(jobs)}")

                    result = await _tailor_single_job(
                        fresh_job, current_user, bulk_session, redis_client
                    )
                    results.append(result)
                    await bulk_session.commit()

                success_count = sum(1 for r in results if r.get("status") == "success")
                await _pub(redis_client, f"\n{'='*50}")
                await _pub(redis_client, f"🏁 Bulk tailoring complete: {success_count}/{len(jobs)} successful")
        except Exception as e:
            logger.error("bulk_tailor_failed", error=str(e))
            await _pub(redis_client, f"❌ Bulk tailoring failed: {str(e)[:100]}")
        finally:
            await engine.dispose()
            if redis_client:
                await redis_client.aclose()

    asyncio.ensure_future(_run_bulk())

    return {
        "status": "started",
        "message": f"Bulk tailoring started for {len(jobs)} jobs. Watch the Live Terminal for progress.",
        "job_ids": [j.id for j in jobs],
    }
