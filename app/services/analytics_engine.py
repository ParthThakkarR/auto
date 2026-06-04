"""Analytics engine — calculates KPIs and generates weekly snapshots.

Tracks: interview conversion, application conversion, resume version performance,
company success rate, skill gap trends, and LLM cost analytics.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.application import Application
from app.models.application_event import ApplicationEvent
from app.models.resume_version import ResumeVersion
from app.models.analytics_snapshot import AnalyticsSnapshot
from app.models.job import Job
from app.models.llm_cost_log import LLMCostLog
from app.models.skill_gap_log import SkillGapLog
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class AnalyticsEngine:
    """Calculate analytics KPIs and generate weekly snapshots."""

    async def calculate_kpis(self, session: AsyncSession) -> dict:
        """Calculate all current KPIs."""
        stats = {}

        # Total applications
        total = await session.execute(select(func.count(Application.id)))
        stats["total_applications"] = total.scalar() or 0

        # By status
        for status in ["Saved", "Applied", "OA", "Interview", "Offer", "Rejected"]:
            count = await session.execute(
                select(func.count(Application.id)).where(Application.status == status)
            )
            stats[f"status_{status.lower()}"] = count.scalar() or 0

        # Conversion rates
        applied = stats.get("status_applied", 0) + stats.get("status_interview", 0) + stats.get("status_offer", 0) + stats.get("status_rejected", 0)
        interviews = stats.get("status_interview", 0) + stats.get("status_offer", 0)
        offers = stats.get("status_offer", 0)

        stats["interview_conversion_rate"] = (
            round(interviews / applied * 100, 1) if applied > 0 else 0.0
        )
        stats["offer_conversion_rate"] = (
            round(offers / applied * 100, 1) if applied > 0 else 0.0
        )

        # Total jobs found
        total_jobs = await session.execute(select(func.count(Job.id)))
        stats["total_jobs_found"] = total_jobs.scalar() or 0

        return stats

    async def resume_version_performance(self, session: AsyncSession) -> dict:
        """Analyze which resume versions lead to interviews.

        Groups by keyword_coverage buckets and calculates interview rate per bucket.
        """
        # Get all applications with resume versions
        result = await session.execute(
            select(
                ResumeVersion.keyword_coverage,
                ResumeVersion.skill_coverage,
                Application.status,
            )
            .join(Application, Application.resume_version_id == ResumeVersion.id)
            .where(Application.status.in_(["Applied", "Interview", "Offer", "Rejected"]))
        )

        rows = result.all()
        if not rows:
            return {}

        # Bucket by keyword_coverage ranges
        buckets = {"0-50%": {"total": 0, "interviews": 0}, "50-75%": {"total": 0, "interviews": 0}, "75-100%": {"total": 0, "interviews": 0}}

        for kw_cov, sk_cov, status in rows:
            if kw_cov < 0.5:
                bucket = "0-50%"
            elif kw_cov < 0.75:
                bucket = "50-75%"
            else:
                bucket = "75-100%"

            buckets[bucket]["total"] += 1
            if status in ("Interview", "Offer"):
                buckets[bucket]["interviews"] += 1

        performance = {}
        for bucket, data in buckets.items():
            total = data["total"]
            performance[bucket] = {
                "total": total,
                "interviews": data["interviews"],
                "interview_rate": round(data["interviews"] / total * 100, 1) if total > 0 else 0.0,
            }

        return performance

    async def company_success_rates(self, session: AsyncSession) -> dict:
        """Calculate success rate per company."""
        result = await session.execute(
            select(
                Job.company,
                Application.status,
                func.count(Application.id).label("count"),
            )
            .join(Application, Application.job_id == Job.id)
            .group_by(Job.company, Application.status)
        )

        company_data: dict[str, dict[str, int]] = {}
        for company, status, count in result.all():
            if company not in company_data:
                company_data[company] = {"total": 0, "positive": 0}
            company_data[company]["total"] += count
            if status in ("Interview", "Offer"):
                company_data[company]["positive"] += count

        return {
            company: {
                **data,
                "success_rate": round(data["positive"] / data["total"] * 100, 1) if data["total"] > 0 else 0.0,
            }
            for company, data in company_data.items()
        }

    async def llm_cost_summary(self, session: AsyncSession, days: int = 30) -> dict:
        """Summarize LLM costs over the last N days."""
        cutoff = date.today() - timedelta(days=days)

        result = await session.execute(
            select(
                LLMCostLog.task,
                LLMCostLog.model,
                func.sum(LLMCostLog.cost_usd).label("total_cost"),
                func.sum(LLMCostLog.total_tokens).label("total_tokens"),
                func.count(LLMCostLog.id).label("call_count"),
            )
            .where(LLMCostLog.created_at >= cutoff)
            .group_by(LLMCostLog.task, LLMCostLog.model)
        )

        costs = {}
        total_cost = 0.0
        total_tokens = 0

        for task, model, cost, tokens, calls in result.all():
            key = f"{task}/{model}"
            costs[key] = {
                "cost_usd": round(cost, 4),
                "tokens": tokens,
                "calls": calls,
            }
            total_cost += cost
            total_tokens += tokens

        return {
            "by_task_model": costs,
            "total_cost_usd": round(total_cost, 4),
            "total_tokens": total_tokens,
            "period_days": days,
        }

    async def create_weekly_snapshot(self, session: AsyncSession) -> AnalyticsSnapshot:
        """Create a weekly analytics snapshot."""
        kpis = await self.calculate_kpis(session)
        resume_perf = await self.resume_version_performance(session)
        company_rates = await self.company_success_rates(session)
        llm_costs = await self.llm_cost_summary(session, days=7)

        # Get top missing skills
        skill_result = await session.execute(
            select(
                SkillGapLog.skill_name,
                func.sum(SkillGapLog.frequency).label("freq"),
            )
            .where(SkillGapLog.week_start >= date.today() - timedelta(weeks=4))
            .group_by(SkillGapLog.skill_name)
            .order_by(func.sum(SkillGapLog.frequency).desc())
            .limit(10)
        )
        top_skills = [{"skill": row.skill_name, "frequency": row.freq} for row in skill_result.all()]

        snapshot = AnalyticsSnapshot(
            snapshot_date=date.today(),
            total_jobs_found=kpis.get("total_jobs_found", 0),
            total_applications=kpis.get("total_applications", 0),
            interviews_scheduled=kpis.get("status_interview", 0),
            offers_received=kpis.get("status_offer", 0),
            rejections=kpis.get("status_rejected", 0),
            interview_conversion_rate=kpis.get("interview_conversion_rate", 0.0),
            application_conversion_rate=kpis.get("offer_conversion_rate", 0.0),
            top_missing_skills=top_skills,
            company_success_rates=company_rates,
            resume_version_performance=resume_perf,
            total_llm_cost_usd=llm_costs.get("total_cost_usd", 0.0),
            total_llm_tokens=llm_costs.get("total_tokens", 0),
        )

        session.add(snapshot)
        await session.flush()

        logger.info(
            "analytics_snapshot_created",
            date=str(snapshot.snapshot_date),
            applications=snapshot.total_applications,
            interview_rate=f"{snapshot.interview_conversion_rate}%",
        )

        return snapshot
