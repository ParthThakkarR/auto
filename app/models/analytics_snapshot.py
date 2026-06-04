"""Analytics snapshot model — weekly KPI snapshots for trend analysis."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, JSON, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AnalyticsSnapshot(Base):
    __tablename__ = "analytics_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    snapshot_date: Mapped[date] = mapped_column(Date, unique=True)

    total_jobs_found: Mapped[int] = mapped_column(Integer, default=0)
    total_applications: Mapped[int] = mapped_column(Integer, default=0)
    interviews_scheduled: Mapped[int] = mapped_column(Integer, default=0)
    offers_received: Mapped[int] = mapped_column(Integer, default=0)
    rejections: Mapped[int] = mapped_column(Integer, default=0)

    interview_conversion_rate: Mapped[float] = mapped_column(Float, default=0.0)
    application_conversion_rate: Mapped[float] = mapped_column(Float, default=0.0)

    top_missing_skills: Mapped[list] = mapped_column(JSON, default=list)
    company_success_rates: Mapped[dict] = mapped_column(JSON, default=dict)
    resume_version_performance: Mapped[dict] = mapped_column(JSON, default=dict)

    # LLM cost tracking for this period
    total_llm_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    total_llm_tokens: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<AnalyticsSnapshot(date={self.snapshot_date})>"
