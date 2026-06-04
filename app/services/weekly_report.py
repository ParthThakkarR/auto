"""Weekly report generator — compiles analytics into a summary report."""

from __future__ import annotations

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.analytics_engine import AnalyticsEngine
from app.services.learning_engine import LearningEngine
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class WeeklyReportGenerator:
    """Generate weekly career reports with analytics and recommendations."""

    def __init__(
        self,
        analytics: AnalyticsEngine,
        learning: LearningEngine,
    ):
        self.analytics = analytics
        self.learning = learning

    async def generate(self, session: AsyncSession) -> str:
        """Generate a full weekly report as formatted text."""

        kpis = await self.analytics.calculate_kpis(session)
        resume_perf = await self.analytics.resume_version_performance(session)
        company_rates = await self.analytics.company_success_rates(session)
        llm_costs = await self.analytics.llm_cost_summary(session, days=7)
        top_skills = await self.learning.get_top_missing_skills(session)
        recommendations = await self.learning.generate_recommendations(session)

        report = f"""
╔══════════════════════════════════════════════════════╗
║          WEEKLY CAREER REPORT — {date.today()}       ║
╚══════════════════════════════════════════════════════╝

📊 APPLICATION PIPELINE
────────────────────────
  Jobs Found:        {kpis.get('total_jobs_found', 0)}
  Applications:      {kpis.get('total_applications', 0)}
  Applied:           {kpis.get('status_applied', 0)}
  Interviews:        {kpis.get('status_interview', 0)}
  Offers:            {kpis.get('status_offer', 0)}
  Rejected:          {kpis.get('status_rejected', 0)}

📈 CONVERSION RATES
────────────────────────
  Interview Rate:    {kpis.get('interview_conversion_rate', 0)}%
  Offer Rate:        {kpis.get('offer_conversion_rate', 0)}%

"""

        if resume_perf:
            report += "📄 RESUME VERSION PERFORMANCE\n────────────────────────\n"
            for bucket, data in resume_perf.items():
                report += (
                    f"  Keyword Coverage {bucket}: "
                    f"{data['interviews']}/{data['total']} interviews "
                    f"({data['interview_rate']}%)\n"
                )
            report += "\n"

        if company_rates:
            report += "🏢 COMPANY SUCCESS RATES\n────────────────────────\n"
            sorted_companies = sorted(
                company_rates.items(),
                key=lambda x: x[1].get("success_rate", 0),
                reverse=True,
            )
            for company, data in sorted_companies[:10]:
                report += (
                    f"  {company}: {data['positive']}/{data['total']} "
                    f"({data['success_rate']}%)\n"
                )
            report += "\n"

        if top_skills:
            report += "🎯 TOP MISSING SKILLS (Last 4 Weeks)\n────────────────────────\n"
            for i, skill in enumerate(top_skills, 1):
                trend_icon = {"trending_up": "↑", "trending_down": "↓", "stable": "→"}.get(
                    skill.get("trend", "stable"), "→"
                )
                report += (
                    f"  {i}. {skill['skill'].title()} "
                    f"(found in {skill['frequency']} JDs, {trend_icon})\n"
                )
            report += "\n"

        if recommendations:
            report += "📚 LEARNING RECOMMENDATIONS\n────────────────────────\n"
            report += recommendations + "\n\n"

        if llm_costs:
            report += "💰 LLM COST SUMMARY (Last 7 Days)\n────────────────────────\n"
            report += f"  Total Cost: ${llm_costs.get('total_cost_usd', 0):.4f}\n"
            report += f"  Total Tokens: {llm_costs.get('total_tokens', 0):,}\n"
            for key, data in llm_costs.get("by_task_model", {}).items():
                report += f"  {key}: ${data['cost_usd']:.4f} ({data['calls']} calls)\n"

        logger.info("weekly_report_generated")
        return report.strip()
