"""Job alert rule model — configurable notification rules per user."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class JobAlertRule(Base):
    __tablename__ = "job_alert_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255))

    # Filter criteria
    min_match_score: Mapped[float] = mapped_column(Float, default=60.0)
    required_skills: Mapped[list] = mapped_column(JSON, default=list)
    # e.g., ["Python", "TensorFlow"] — job must have at least one of these
    excluded_companies: Mapped[list] = mapped_column(JSON, default=list)
    preferred_locations: Mapped[list] = mapped_column(JSON, default=list)
    role_keywords: Mapped[list] = mapped_column(JSON, default=list)
    # e.g., ["ML", "AI", "GenAI"] — role title must contain one of these

    # Notification settings
    notify_telegram: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=False)
    priorities: Mapped[list] = mapped_column(JSON, default=lambda: ["high", "medium"])

    # State
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<JobAlertRule(id={self.id}, name={self.name!r}, active={self.is_active})>"
