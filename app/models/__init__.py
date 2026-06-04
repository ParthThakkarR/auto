"""SQLAlchemy models — import all models here so Alembic can discover them."""

from app.models.base import Base
from app.models.user_profile import UserProfile
from app.models.job import Job
from app.models.resume_version import ResumeVersion
from app.models.application import Application
from app.models.application_event import ApplicationEvent
from app.models.generated_document import GeneratedDocument
from app.models.recruiter import Recruiter
from app.models.skill_gap_log import SkillGapLog
from app.models.analytics_snapshot import AnalyticsSnapshot
from app.models.llm_cost_log import LLMCostLog
from app.models.job_alert_rule import JobAlertRule
from app.models.resume_experiment import ResumeExperiment
from app.models.github_profile import GitHubProfile
from app.models.company_intelligence import CompanyIntelligence

__all__ = [
    "Base",
    "UserProfile",
    "Job",
    "ResumeVersion",
    "Application",
    "ApplicationEvent",
    "GeneratedDocument",
    "Recruiter",
    "SkillGapLog",
    "AnalyticsSnapshot",
    "LLMCostLog",
    "JobAlertRule",
    "ResumeExperiment",
    "GitHubProfile",
    "CompanyIntelligence",
]
