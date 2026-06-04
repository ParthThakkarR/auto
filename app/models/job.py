"""Job model — discovered job listings with full scoring breakdown."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company: Mapped[str] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(String(255), index=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Extracted from JD
    skills_required: Mapped[list] = mapped_column(JSON, default=list)
    skills_preferred: Mapped[list] = mapped_column(JSON, default=list)
    experience_required: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str] = mapped_column(Text)
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[list] = mapped_column(JSON, default=list)

    # Source info
    application_url: Mapped[str] = mapped_column(String(1000), unique=True)
    date_posted: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(50))  # greenhouse, lever, yc, etc.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    interview_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Scoring — 5-factor breakdown
    final_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    skill_match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    project_match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    resume_strength_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    freshness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    company_pref_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Match details
    matched_skills: Mapped[list] = mapped_column(JSON, default=list)
    missing_skills: Mapped[list] = mapped_column(JSON, default=list)
    priority: Mapped[str | None] = mapped_column(String(20), nullable=True)  # high/medium/low

    # Vector DB reference
    qdrant_point_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Tailored resume tracking
    tailored_resume_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    tailoring_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # pending/processing/done/failed

    # JD analysis cache
    jd_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    jd_analysis_cached: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Job(id={self.id}, company={self.company!r}, role={self.role!r})>"
