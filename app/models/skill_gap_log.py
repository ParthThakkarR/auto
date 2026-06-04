"""Skill gap log model — tracks missing skills from JD analyses."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SkillGapLog(Base):
    __tablename__ = "skill_gap_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    skill_name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # e.g., "framework", "cloud", "language", "tool"
    frequency: Mapped[int] = mapped_column(Integer, default=1)
    week_start: Mapped[date] = mapped_column(Date, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<SkillGapLog(skill={self.skill_name!r}, freq={self.frequency})>"
