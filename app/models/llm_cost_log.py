"""LLM cost log model — tracks token usage and cost per LLM call."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LLMCostLog(Base):
    __tablename__ = "llm_cost_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # Which task triggered the call
    task: Mapped[str] = mapped_column(String(50), index=True)
    # e.g., "analysis", "resume", "coverletter", "recruiter"

    provider: Mapped[str] = mapped_column(String(50))  # openai, anthropic, etc.
    model: Mapped[str] = mapped_column(String(100))  # gpt-4o-mini, claude-sonnet, etc.

    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # Estimated cost in USD
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    # Response latency in milliseconds
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)

    # Optional reference to what this call was for
    reference_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # e.g., "job", "resume_version"
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Whether a fallback model was used
    fallback_used: Mapped[bool] = mapped_column(default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<LLMCostLog(task={self.task!r}, model={self.model!r}, "
            f"tokens={self.total_tokens}, cost=${self.cost_usd:.4f})>"
        )
