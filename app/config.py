"""Application configuration via Pydantic Settings.

Loads from .env file with per-task LLM model routing,
vector DB selection, and all service configuration.
"""

from __future__ import annotations

from pathlib import Path
from functools import lru_cache

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    """Central configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # === Database ===
    DATABASE_URL: str = "sqlite+aiosqlite:///./dev.db"

    # === Celery / Redis ===
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # === Vector Database ===
    VECTOR_DB: str = "chroma"  # "qdrant" or "chroma"
    QDRANT_URL: str = "http://localhost:6333"
    CHROMA_PERSIST_DIR: str = "./chroma_data"

    # === LLM Provider API Keys ===
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    # === Per-Task LLM Model Routing ===
    # Format: "provider/model-name"
    LLM_ANALYSIS_MODEL: str = "gemini/gemini-2.5-flash"
    LLM_RESUME_MODEL: str = "gemini/gemini-2.5-flash"
    LLM_COVERLETTER_MODEL: str = "gemini/gemini-2.5-flash"
    LLM_RECRUITER_MODEL: str = "gemini/gemini-2.5-flash"

    # === Ollama Fallback Models ===
    OLLAMA_ANALYSIS_MODEL: str = "qwen3:8b"
    OLLAMA_RESUME_MODEL: str = "qwen3:8b"
    OLLAMA_COVERLETTER_MODEL: str = "qwen3:8b"
    OLLAMA_RECRUITER_MODEL: str = "qwen3:8b"

    # === Embedding Model ===
    EMBEDDING_MODEL: str = "BAAI/bge-base-en-v1.5"

    # === Telegram ===
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # === Google Sheets ===
    GOOGLE_SHEETS_CREDENTIALS_JSON: str = ""
    GOOGLE_SHEETS_SPREADSHEET_ID: str = ""

    # === GitHub Analyzer ===
    GITHUB_TOKEN: str = ""

    # === Application Settings ===
    OUTPUT_DIR: str = "./output"
    DATA_DIR: str = "./data"
    SCRAPE_INTERVAL_HOURS: int = 24
    DAILY_NOTIFICATION_HOUR: int = 9
    DAILY_NOTIFICATION_MINUTE: int = 0
    TIMEZONE: str = "Asia/Kolkata"

    # === Rate Limiting ===
    SCRAPER_DELAY_SECONDS: float = 3.0
    LLM_RATE_LIMIT_RPM: int = 60

    # === Server ===
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = False

    # === Derived paths ===
    @property
    def tailored_resumes_dir(self) -> Path:
        return Path(self.OUTPUT_DIR) / "tailored_resumes"

    @property
    def cover_letters_dir(self) -> Path:
        return Path(self.OUTPUT_DIR) / "cover_letters"

    @property
    def recruiter_messages_dir(self) -> Path:
        return Path(self.OUTPUT_DIR) / "recruiter_messages"

    @property
    def weekly_reports_dir(self) -> Path:
        return Path(self.OUTPUT_DIR) / "weekly_reports"

    def ensure_dirs(self) -> None:
        """Create all output directories if they don't exist."""
        for d in [
            self.tailored_resumes_dir,
            self.cover_letters_dir,
            self.recruiter_messages_dir,
            self.weekly_reports_dir,
            Path(self.DATA_DIR),
        ]:
            d.mkdir(parents=True, exist_ok=True)


class StaticConfig:
    """Loads static configuration from config.yaml."""

    def __init__(self, path: str = "config.yaml"):
        config_path = Path(path)
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                self._data = yaml.safe_load(f) or {}
        else:
            self._data = {}

    @property
    def greenhouse_boards(self) -> list[str]:
        return self._data.get("company_boards", {}).get("greenhouse", [])

    @property
    def lever_boards(self) -> list[str]:
        return self._data.get("company_boards", {}).get("lever", [])

    @property
    def ashby_boards(self) -> list[str]:
        return self._data.get("company_boards", {}).get("ashby", [])

    @property
    def workable_boards(self) -> list[str]:
        return self._data.get("company_boards", {}).get("workable", [])

    @property
    def linkedin_locations(self) -> list[str]:
        return self._data.get("linkedin", {}).get("locations", ["India"])

    @property
    def naukri_locations(self) -> list[str]:
        return self._data.get("naukri", {}).get("locations", ["India"])

    @property
    def indeed_locations(self) -> list[str]:
        return self._data.get("indeed", {}).get("locations", ["Remote"])

    @property
    def accepted_roles(self) -> list[str]:
        return self._data.get("accepted_roles", [])

    @property
    def rejected_title_keywords(self) -> list[str]:
        return self._data.get("rejected_title_keywords", [])

    @property
    def max_experience_years(self) -> int:
        return self._data.get("max_experience_years", 2)

    @property
    def user_agents(self) -> list[str]:
        return self._data.get("scraper", {}).get("user_agents", [])

    @property
    def scraper_max_retries(self) -> int:
        return self._data.get("scraper", {}).get("max_retries", 3)

    @property
    def scraper_timeout(self) -> int:
        return self._data.get("scraper", {}).get("timeout_seconds", 30)

    @property
    def tailoring_rules(self) -> list[str]:
        return self._data.get("tailoring", {}).get("rules", [])

    @property
    def freshness_decay_rate(self) -> float:
        return self._data.get("ranking", {}).get("freshness_decay_rate", 0.03)

    @property
    def default_alert_min_score(self) -> int:
        return self._data.get("default_alerts", {}).get("min_match_score", 60)

    @property
    def default_alert_priorities(self) -> list[str]:
        return self._data.get("default_alerts", {}).get("notify_priorities", ["high", "medium"])

    @property
    def interview_prob_weights(self) -> dict[str, float]:
        return self._data.get("interview_probability", {
            "skill_weight": 0.40,
            "project_weight": 0.30,
            "company_weight": 0.20,
            "freshness_weight": 0.10
        })


@lru_cache()
def get_settings() -> Settings:
    """Cached singleton for Settings."""
    return Settings()


@lru_cache()
def get_static_config() -> StaticConfig:
    """Cached singleton for StaticConfig."""
    return StaticConfig()
