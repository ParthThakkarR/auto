from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CompanyIntelligence(Base):
    __tablename__ = "company_intelligence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_name: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    applications_sent: Mapped[int] = mapped_column(Integer, default=0)
    interviews_received: Mapped[int] = mapped_column(Integer, default=0)
    response_rate: Mapped[float] = mapped_column(Float, default=0.0)
    avg_match_score: Mapped[float] = mapped_column(Float, default=0.0)
