"""FastAPI dependency injection and application lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings, get_static_config, Settings
from app.database import init_db, async_session_factory
from app.infrastructure.scheduler import start_scheduler, stop_scheduler
from app.llm.router import LLMRouter
from app.vector.factory import create_vector_store, init_collections
from app.vector.embeddings import get_embedding_service
from app.services.resume_analyzer import ResumeAnalyzer
from app.services.jd_analyzer import JDAnalyzer
from app.services.matching_engine import MatchingEngine
from app.services.metrics_calculator import MetricsCalculator
from app.services.resume_tailor import ResumeTailor
from app.services.resume_version_manager import ResumeVersionManager
from app.services.pdf_generator import PDFGenerator
from app.services.cover_letter_generator import CoverLetterGenerator
from app.services.recruiter_message_generator import RecruiterMessageGenerator
from app.services.recruiter_discovery import RecruiterDiscoveryService
from app.services.application_tracker import ApplicationTracker
from app.services.learning_engine import LearningEngine
from app.services.analytics_engine import AnalyticsEngine
from app.services.weekly_report import WeeklyReportGenerator
from app.scrapers.orchestrator import ScraperOrchestrator
from app.telegram_bot.bot import TelegramBot
from app.infrastructure.logging import setup_logging, get_logger

logger = get_logger(__name__)


class ServiceContainer:
    """Dependency injection container holding all application singletons."""
    llm_router: LLMRouter
    vector_store: any
    embeddings: any
    resume_analyzer: ResumeAnalyzer
    jd_analyzer: JDAnalyzer
    matching_engine: MatchingEngine
    metrics_calculator: MetricsCalculator
    resume_tailor: ResumeTailor
    resume_version_manager: ResumeVersionManager
    pdf_generator: PDFGenerator
    cover_letter_generator: CoverLetterGenerator
    recruiter_message_generator: RecruiterMessageGenerator
    recruiter_discovery: RecruiterDiscoveryService
    application_tracker: ApplicationTracker
    learning_engine: LearningEngine
    analytics_engine: AnalyticsEngine
    weekly_report: WeeklyReportGenerator
    scraper_orchestrator: ScraperOrchestrator
    telegram_bot: TelegramBot


container = ServiceContainer()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    settings = get_settings()
    static_config = get_static_config()

    # Initialize logging
    setup_logging(debug=settings.DEBUG)
    logger.info("application_startup_begins")

    # Initialize Database
    await init_db()

    # Initialize Vector Store & Embeddings
    container.vector_store = create_vector_store(settings)
    await init_collections(container.vector_store)
    container.embeddings = get_embedding_service()

    # Initialize LLM Router
    container.llm_router = LLMRouter(settings)

    # Initialize core services
    container.resume_analyzer = ResumeAnalyzer(
        container.llm_router, container.embeddings, container.vector_store
    )
    container.jd_analyzer = JDAnalyzer(
        container.llm_router, container.embeddings, container.vector_store
    )
    container.matching_engine = MatchingEngine(
        container.embeddings, container.vector_store
    )
    container.metrics_calculator = MetricsCalculator()
    container.resume_tailor = ResumeTailor(
        container.llm_router, container.metrics_calculator
    )
    container.resume_version_manager = ResumeVersionManager()
    container.pdf_generator = PDFGenerator()
    container.cover_letter_generator = CoverLetterGenerator(
        container.llm_router, container.pdf_generator
    )
    container.recruiter_message_generator = RecruiterMessageGenerator(
        container.llm_router
    )
    container.recruiter_discovery = RecruiterDiscoveryService(
        container.llm_router
    )
    container.application_tracker = ApplicationTracker()
    container.learning_engine = LearningEngine(container.llm_router)
    container.analytics_engine = AnalyticsEngine()
    container.weekly_report = WeeklyReportGenerator(
        container.analytics_engine, container.learning_engine
    )
    container.scraper_orchestrator = ScraperOrchestrator(static_config)

    # Initialize and start Telegram Bot
    container.telegram_bot = TelegramBot(settings)
    await container.telegram_bot.start()
    start_scheduler()

    logger.info("application_startup_complete")
    yield

    # Shutdown
    logger.info("application_shutdown_begins")
    stop_scheduler()
    await container.telegram_bot.stop()
    logger.info("application_shutdown_complete")


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for getting a database session."""
    async with async_session_factory() as session:
        yield session


# Dependency getters for API routes
def get_scraper_orchestrator() -> ScraperOrchestrator:
    return container.scraper_orchestrator

def get_jd_analyzer() -> JDAnalyzer:
    return container.jd_analyzer

def get_matching_engine() -> MatchingEngine:
    return container.matching_engine

def get_resume_tailor() -> ResumeTailor:
    return container.resume_tailor

def get_resume_version_manager() -> ResumeVersionManager:
    return container.resume_version_manager

def get_pdf_generator() -> PDFGenerator:
    return container.pdf_generator

def get_cover_letter_generator() -> CoverLetterGenerator:
    return container.cover_letter_generator

def get_recruiter_message_generator() -> RecruiterMessageGenerator:
    return container.recruiter_message_generator

def get_recruiter_discovery() -> RecruiterDiscoveryService:
    return container.recruiter_discovery

def get_application_tracker() -> ApplicationTracker:
    return container.application_tracker

def get_learning_engine() -> LearningEngine:
    return container.learning_engine

def get_analytics_engine() -> AnalyticsEngine:
    return container.analytics_engine

def get_weekly_report() -> WeeklyReportGenerator:
    return container.weekly_report

def get_telegram_bot() -> TelegramBot:
    return container.telegram_bot
