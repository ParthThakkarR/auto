from sqlalchemy import Column, Integer, String, Float, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ResumeExperiment(Base):
    __tablename__ = "resume_experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resume_version_id: Mapped[int] = mapped_column(ForeignKey("resume_versions.id"), nullable=False, index=True)
    variant_name: Mapped[str] = mapped_column(String, nullable=False)
    interview_rate: Mapped[float] = mapped_column(Float, default=0.0)
    offer_rate: Mapped[float] = mapped_column(Float, default=0.0)
    p_value: Mapped[float] = mapped_column(Float, nullable=True)
    is_significant: Mapped[bool] = mapped_column(Boolean, default=False)
