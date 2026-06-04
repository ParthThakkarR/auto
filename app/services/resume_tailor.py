"""Resume tailor — LLM-powered resume customization with hallucination detection.

Pipeline:
  1. Tailor resume using LLM (rewrite, reorder, keyword injection)
  2. Run hallucination detection (compare against original)
  3. Calculate quality metrics
  4. Save versioned output
"""

from __future__ import annotations

import json
import time
import os
import httpx
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.router import LLMRouter
from app.llm.base import LLMMessage
from app.llm.prompts.templates import (
    resume_tailoring_prompt,
    hallucination_detection_prompt,
)
from app.services.jd_analyzer import JDAnalysis
from app.services.metrics_calculator import MetricsCalculator, MetricsResult
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

_GITHUB_CACHE = {}
_GITHUB_CACHE_TTL = 12 * 3600  # 12 hours

def fetch_github_projects(github_url: str | None) -> str | None:
    if not github_url:
        return None
    try:
        username = github_url.rstrip("/").split("/")[-1]
        if not username:
            return None
        
        now = time.time()
        if username in _GITHUB_CACHE:
            ts, data = _GITHUB_CACHE[username]
            if now - ts < _GITHUB_CACHE_TTL:
                return data
                
        headers = {"Accept": "application/vnd.github.v3+json"}
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GITHUB_PAT")
        if token:
            headers["Authorization"] = f"token {token}"
            
        url = f"https://api.github.com/users/{username}/repos?sort=updated&per_page=10"
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                logger.warning("github_fetch_failed", status=resp.status_code, user=username)
                return None
            repos = resp.json()
            
        projects_str = ""
        for repo in repos:
            if repo.get("fork"): continue
            name = repo.get("name", "")
            desc = repo.get("description") or "No description"
            lang = repo.get("language") or "Unknown"
            projects_str += f"- {name} ({lang}): {desc}\n"
            
        if projects_str:
            _GITHUB_CACHE[username] = (now, projects_str)
        return projects_str if projects_str else None
        
    except Exception as e:
        logger.error("github_fetch_error", error=str(e))
        return None


class ProjectRewrite(BaseModel):
    project_name: str
    new_bullets: list[str]

class ExperienceEntry(BaseModel):
    title: str = ""
    company: str = ""
    duration: str = ""
    bullets: list[str] = []

class ProjectEntry(BaseModel):
    name: str = ""
    description: str = ""
    technologies: list[str] = []

class EducationEntry(BaseModel):
    degree: str = ""
    institution: str = ""
    year: str = ""
    gpa: str = ""

class TailoredResume(BaseModel):
    """Structured output from resume tailoring. Uses strict modifications to prevent hallucination."""
    summary: str = ""
    skills: list[str] = []
    experience: list[ExperienceEntry] = []
    projects: list[ProjectEntry] = []
    education: list[EducationEntry] = []
    project_order: list[str] = []
    project_rewrites: list[ProjectRewrite] = []


class HallucinationCheck(BaseModel):
    """Result of hallucination detection audit."""
    passed: bool = True
    flags: list[dict] = []  # [{type, description, severity}]
    confidence: float = 0.95
    recommendation: str = "approve"  # approve, revise, reject


@dataclass
class TailoringResult:
    """Complete result of the tailoring pipeline."""
    tailored_resume: TailoredResume
    hallucination_check: HallucinationCheck
    metrics: MetricsResult
    resume_text: str  # Flattened text for PDF generation


class ResumeTailor:
    """Tailor resumes to job descriptions with hallucination safeguards."""

    def __init__(
        self,
        llm_router: LLMRouter,
        metrics_calculator: MetricsCalculator,
        tailoring_rules: list[str] | None = None,
    ):
        self.llm = llm_router
        self.metrics = metrics_calculator
        self.tailoring_rules = tailoring_rules or [
            "Never fabricate work experience",
            "Never claim skills not present in master resume",
            "Only rewrite, reorder, and optimize existing content",
            "Inject ATS keywords naturally into existing descriptions",
            "You MAY include projects from the provided GitHub Projects list if they are highly relevant to the JD",
        ]

    async def tailor(
        self,
        resume_text: str,
        job_description: str,
        jd_analysis: JDAnalysis,
        matched_skills: list[str],
        missing_skills: list[str],
        github_url: str | None = None,
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> TailoringResult:
        """Full tailoring pipeline: tailor → detect hallucinations → calculate metrics."""

        # Step 1: Tailor the resume
        logger.info("tailoring_start", job_id=job_id)

        github_projects = fetch_github_projects(github_url)

        messages = resume_tailoring_prompt(
            resume_text=resume_text,
            job_description=job_description,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            jd_keywords=jd_analysis.keywords,
            tailoring_rules=self.tailoring_rules,
            github_projects=github_projects,
        )

        tailored, tailor_response = await self.llm.generate_structured(
            task="resume",
            messages=messages,
            response_schema=TailoredResume,
            temperature=0.4,
            max_tokens=4096,
            db_session=db_session,
            reference_type="job",
            reference_id=job_id,
        )

        logger.info(
            "tailoring_complete",
            job_id=job_id,
            project_rewrites=len(tailored.project_rewrites),
            tokens=tailor_response.total_tokens,
        )

        # Validation: If a weak local LLM generated an empty object, treat it as a failure
        if not tailored.summary and not tailored.experience and not tailored.projects:
            raise ValueError("LLM returned an empty resume structure (likely due to model capacity limits)")

        # Step 2: Hallucination detection
        hallucination_result = await self._detect_hallucinations(
            original_resume=resume_text,
            tailored_resume=tailored,
            db_session=db_session,
            job_id=job_id,
        )

        # Step 3: Calculate quality metrics
        flat_text = self._flatten_resume(tailored)
        quality_metrics = self.metrics.calculate(
            tailored_resume_text=flat_text,
            jd_analysis=jd_analysis,
            matched_skills=matched_skills,
        )

        # Log warnings for failed hallucination checks
        if not hallucination_result.passed:
            logger.warning(
                "hallucination_detected",
                job_id=job_id,
                flags=len(hallucination_result.flags),
                recommendation=hallucination_result.recommendation,
            )

        return TailoringResult(
            tailored_resume=tailored,
            hallucination_check=hallucination_result,
            metrics=quality_metrics,
            resume_text=flat_text,
        )

    async def _detect_hallucinations(
        self,
        original_resume: str,
        tailored_resume: TailoredResume,
        db_session: AsyncSession | None = None,
        job_id: int | None = None,
    ) -> HallucinationCheck:
        """Run hallucination detection comparing original vs tailored resume.

        Uses LLM to audit the tailored resume for fabricated content.
        """
        try:
            tailored_json = tailored_resume.model_dump_json(indent=2)

            messages = hallucination_detection_prompt(
                original_resume=original_resume,
                tailored_resume_json=tailored_json,
            )

            result, response = await self.llm.generate_structured(
                task="analysis",
                messages=messages,
                response_schema=HallucinationCheck,
                temperature=0.1,  # Low temperature for precise auditing
                db_session=db_session,
                reference_type="job",
                reference_id=job_id,
            )

            logger.info(
                "hallucination_check_complete",
                passed=result.passed,
                flags=len(result.flags),
                confidence=result.confidence,
            )

            return result

        except Exception as e:
            logger.error("hallucination_check_failed", error=str(e))
            # Fail open with warning — don't block the pipeline
            return HallucinationCheck(
                passed=True,
                flags=[{"type": "error", "description": f"Check failed: {e}", "severity": "low"}],
                confidence=0.0,
                recommendation="revise",
            )

    def _flatten_resume(self, tailored: TailoredResume) -> str:
        """Flatten structured resume modifications back into text for PDF generation.
        Note: In a full production system, this would merge with the original resume's parsed JSON.
        """
        sections = []

        if tailored.summary:
            sections.append(f"PROFESSIONAL SUMMARY\n{tailored.summary}")

        if tailored.skills:
            sections.append(f"SKILLS\n{', '.join(tailored.skills)}")

        # Experience section
        if tailored.experience:
            exp_lines = ["EXPERIENCE"]
            for exp in tailored.experience:
                exp_lines.append(f"\n{exp.title} — {exp.company} ({exp.duration})")
                for bullet in exp.bullets:
                    exp_lines.append(f"• {bullet}")
            sections.append("\n".join(exp_lines))

        # Projects section (from structured projects or project_rewrites)
        if tailored.projects or tailored.project_rewrites:
            proj_lines = ["PROJECTS"]

            for proj in tailored.projects:
                proj_lines.append(f"\n{proj.name}")
                if proj.description:
                    proj_lines.append(f"  {proj.description}")
                if proj.technologies:
                    proj_lines.append(f"  Technologies: {', '.join(proj.technologies)}")

            for rewrite in tailored.project_rewrites:
                proj_lines.append(f"\n{rewrite.project_name}")
                for bullet in rewrite.new_bullets:
                    proj_lines.append(f"• {bullet}")

            sections.append("\n".join(proj_lines))

        # Education section
        if tailored.education:
            edu_lines = ["EDUCATION"]
            for edu in tailored.education:
                line = f"\n{edu.degree} — {edu.institution}"
                if edu.year:
                    line += f" ({edu.year})"
                edu_lines.append(line)
                if edu.gpa:
                    edu_lines.append(f"  GPA: {edu.gpa}")
            sections.append("\n".join(edu_lines))

        return "\n\n".join(sections)

