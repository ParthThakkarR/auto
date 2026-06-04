"""LLM Router — routes tasks to configured providers with cost tracking.

Reads per-task model config from environment variables:
  LLM_ANALYSIS_MODEL=openai/gpt-4o-mini
  LLM_RESUME_MODEL=anthropic/claude-sonnet-4-20250514
  LLM_COVERLETTER_MODEL=gemini/gemini-2.0-flash
  LLM_RECRUITER_MODEL=openrouter/meta-llama/llama-3-70b

Switching models requires changing only the .env file — zero code changes.
"""

from __future__ import annotations

import time
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

T = TypeVar("T", bound=BaseModel)

from app.config import Settings
from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.models.llm_cost_log import LLMCostLog
from app.infrastructure.rate_limiter import llm_rate_limiter
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class LLMRouter:
    """Routes LLM tasks to the configured provider + model.

    Each task type (analysis, resume, coverletter, recruiter)
    can use a different provider and model, configured via env vars.
    """

    # Task name → env var mapping
    TASK_ENV_MAP = {
        "analysis": "LLM_ANALYSIS_MODEL",
        "resume": "LLM_RESUME_MODEL",
        "coverletter": "LLM_COVERLETTER_MODEL",
        "recruiter": "LLM_RECRUITER_MODEL",
    }

    def __init__(self, settings: Settings):
        self.settings = settings
        self._providers: dict[str, LLMProvider] = {}
        self._task_routes: dict[str, tuple[str, str]] = {}  # task → (provider, model)

        self._init_providers()
        self._init_routes()

    def _init_providers(self) -> None:
        """Initialize only the providers that have API keys configured."""
        if self.settings.OPENAI_API_KEY:
            from app.llm.openai_provider import OpenAIProvider
            self._providers["openai"] = OpenAIProvider(self.settings.OPENAI_API_KEY)
            logger.info("llm_provider_initialized", provider="openai")

        if self.settings.ANTHROPIC_API_KEY:
            from app.llm.anthropic_provider import AnthropicProvider
            self._providers["anthropic"] = AnthropicProvider(self.settings.ANTHROPIC_API_KEY)
            logger.info("llm_provider_initialized", provider="anthropic")

        if self.settings.GEMINI_API_KEY:
            from app.llm.gemini_provider import GeminiProvider
            self._providers["gemini"] = GeminiProvider(self.settings.GEMINI_API_KEY)
            logger.info("llm_provider_initialized", provider="gemini")

        if self.settings.OPENROUTER_API_KEY:
            from app.llm.openrouter_provider import OpenRouterProvider
            self._providers["openrouter"] = OpenRouterProvider(self.settings.OPENROUTER_API_KEY)
            logger.info("llm_provider_initialized", provider="openrouter")

        if not self._providers:
            raise ValueError(
                "No LLM provider API key configured. "
                "Set at least one of: OPENAI_API_KEY, ANTHROPIC_API_KEY, "
                "GEMINI_API_KEY, OPENROUTER_API_KEY"
            )

    def _init_routes(self) -> None:
        """Parse per-task model routes from settings."""
        route_values = {
            "analysis": self.settings.LLM_ANALYSIS_MODEL,
            "resume": self.settings.LLM_RESUME_MODEL,
            "coverletter": self.settings.LLM_COVERLETTER_MODEL,
            "recruiter": self.settings.LLM_RECRUITER_MODEL,
        }

        for task, route_str in route_values.items():
            provider_name, model = self._parse_route(route_str)
            if provider_name not in self._providers:
                raise ValueError(
                    f"Task '{task}' routes to provider '{provider_name}' "
                    f"but no API key is set for it."
                )
            self._task_routes[task] = (provider_name, model)
            logger.info(
                "llm_route_configured",
                task=task,
                provider=provider_name,
                model=model,
            )

    @staticmethod
    def _parse_route(route_str: str) -> tuple[str, str]:
        """Parse 'provider/model' string into (provider, model) tuple.

        Handles multi-segment model names like 'openrouter/meta-llama/llama-3-70b'.
        """
        parts = route_str.split("/", 1)
        if len(parts) != 2:
            raise ValueError(
                f"Invalid LLM route: {route_str!r}. "
                f"Expected format: 'provider/model-name'"
            )
        return parts[0].strip(), parts[1].strip()

    def _get_provider_and_model(self, task: str) -> tuple[LLMProvider, str]:
        """Get the provider instance and model name for a task."""
        if task not in self._task_routes:
            raise ValueError(
                f"Unknown LLM task: {task!r}. "
                f"Valid tasks: {list(self._task_routes.keys())}"
            )
        provider_name, model = self._task_routes[task]
        return self._providers[provider_name], model

    def _get_fallback_provider_and_model(self, task: str) -> tuple[LLMProvider, str]:
        """Get the Ollama fallback provider and model for a task."""
        if "ollama" not in self._providers:
            from app.llm.ollama_provider import OllamaProvider
            self._providers["ollama"] = OllamaProvider()
            
        fallback_routes = {
            "analysis": self.settings.OLLAMA_ANALYSIS_MODEL,
            "resume": self.settings.OLLAMA_RESUME_MODEL,
            "coverletter": self.settings.OLLAMA_COVERLETTER_MODEL,
            "recruiter": self.settings.OLLAMA_RECRUITER_MODEL,
        }
        return self._providers["ollama"], fallback_routes.get(task, "qwen3:8b")

    async def generate(
        self,
        task: str,
        messages: list[LLMMessage],
        temperature: float = 0.7,
        max_tokens: int = 4096,
        db_session: AsyncSession | None = None,
        reference_type: str | None = None,
        reference_id: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate text for a specific task using the configured provider.

        Automatically handles rate limiting and cost logging.
        """
        fallback_triggered = False
        try:
            provider, model = self._get_provider_and_model(task)

            # Rate limit
            await llm_rate_limiter.acquire(f"{provider.provider_name}/{model}")

            logger.info("llm_call_start", task=task, provider=provider.provider_name, model=model)

            response = await provider.generate(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
        except Exception as e:
            logger.warning("llm_call_failed_fallback_triggered", task=task, error=str(e))
            fallback_triggered = True
            provider, model = self._get_fallback_provider_and_model(task)
            
            logger.info("llm_fallback_call_start", task=task, provider=provider.provider_name, model=model)

            response = await provider.generate(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )

        logger.info(
            "llm_call_complete",
            task=task,
            tokens=response.total_tokens,
            cost_usd=f"${response.estimated_cost_usd:.4f}",
            latency_ms=response.latency_ms,
        )

        # Log cost to database
        if db_session:
            await self._log_cost(
                db_session, task, response, reference_type, reference_id, fallback_used=fallback_triggered
            )

        return response

    async def generate_structured(
        self,
        task: str,
        messages: list[LLMMessage],
        response_schema: type[T],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        db_session: AsyncSession | None = None,
        reference_type: str | None = None,
        reference_id: int | None = None,
        **kwargs: Any,
    ) -> tuple[T, LLMResponse]:
        """Generate structured output for a task using the configured provider."""
        fallback_triggered = False
        try:
            provider, model = self._get_provider_and_model(task)
            await llm_rate_limiter.acquire(f"{provider.provider_name}/{model}")
            
            logger.info(
                "llm_structured_call_start",
                task=task,
                provider=provider.provider_name,
                model=model,
                schema=response_schema.__name__,
            )

            parsed, response = await provider.generate_structured(
                messages=messages,
                model=model,
                response_schema=response_schema,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
        except Exception as e:
            original_error = e
            logger.warning("llm_structured_call_failed_fallback_triggered", task=task, error=str(e))
            fallback_triggered = True
            provider, model = self._get_fallback_provider_and_model(task)
            
            logger.info(
                "llm_structured_fallback_call_start",
                task=task,
                provider=provider.provider_name,
                model=model,
                schema=response_schema.__name__,
            )

            try:
                parsed, response = await provider.generate_structured(
                    messages=messages,
                    model=model,
                    response_schema=response_schema,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )
            except Exception as fallback_error:
                logger.error("llm_fallback_failed", error=str(fallback_error))
                raise original_error from fallback_error

        logger.info(
            "llm_structured_call_complete",
            task=task,
            tokens=response.total_tokens,
            cost_usd=f"${response.estimated_cost_usd:.4f}",
            latency_ms=response.latency_ms,
        )

        if db_session:
            await self._log_cost(
                db_session, task, response, reference_type, reference_id, fallback_used=fallback_triggered
            )

        return parsed, response

    async def _log_cost(
        self,
        session: AsyncSession,
        task: str,
        response: LLMResponse,
        reference_type: str | None,
        reference_id: int | None,
        fallback_used: bool = False,
    ) -> None:
        """Persist LLM cost to the database for analytics."""
        try:
            cost_log = LLMCostLog(
                task=task,
                provider=response.provider,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                total_tokens=response.total_tokens,
                cost_usd=response.estimated_cost_usd,
                latency_ms=response.latency_ms,
                reference_type=reference_type,
                reference_id=reference_id,
                fallback_used=fallback_used,
            )
            session.add(cost_log)
            # Don't await commit — let the request-scope session handle it
        except Exception as e:
            logger.warning("llm_cost_log_failed", error=str(e))

    @property
    def available_providers(self) -> list[str]:
        """List initialized provider names."""
        return list(self._providers.keys())

    @property
    def route_summary(self) -> dict[str, str]:
        """Return task → provider/model mapping for debugging."""
        return {
            task: f"{p}/{m}" for task, (p, m) in self._task_routes.items()
        }
