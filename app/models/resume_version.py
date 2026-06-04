"""Resume version model — tracks every tailored resume with measurable metrics."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ResumeVersion(Base):
    __tablename__ = "resume_versions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    company: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(255))
    version_number: Mapped[int] = mapped_column(Integer, default=1)
    resume_path: Mapped[str] = mapped_column(String(500))

    # Measurable metrics (replaces fake ATS scores)
    keyword_coverage: Mapped[float] = mapped_column(Float, default=0.0)  # 0.0-1.0
    skill_coverage: Mapped[float] = mapped_column(Float, default=0.0)  # 0.0-1.0
    formatting_compliance: Mapped[float] = mapped_column(Float, default=0.0)  # 0.0-1.0
    missing_requirements: Mapped[list] = mapped_column(JSON, default=list)

    # What was changed from master
    tailoring_changes: Mapped[dict] = mapped_column(JSON, default=dict)
    structured_edits: Mapped[dict] = mapped_column(JSON, default=dict)

    # Hallucination detection results
    hallucination_check: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # {"passed": true, "flags": [], "confidence": 0.95}

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<ResumeVersion(id={self.id}, company={self.company!r}, "
            f"role={self.role!r}, v{self.version_number})>"
        )
