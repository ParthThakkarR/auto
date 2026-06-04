"""Abstract base class for LLM providers.

All providers must implement generate() and generate_structured().
The interface is unified — callers never know which provider runs underneath.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMResponse:
    """Standardized response from any LLM provider."""

    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    provider: str = ""
    latency_ms: int = 0

    @property
    def estimated_cost_usd(self) -> float:
        """Estimate cost based on provider pricing (approximate).

        Pricing as of 2025 — update as needed.
        """
        pricing = {
            # provider/model: (input_per_1M, output_per_1M)
            "openai/gpt-4o-mini": (0.15, 0.60),
            "openai/gpt-4o": (2.50, 10.00),
            "anthropic/claude-sonnet-4-20250514": (3.00, 15.00),
            "anthropic/claude-3-5-haiku-20241022": (0.80, 4.00),
            "gemini/gemini-2.0-flash": (0.075, 0.30),
            "gemini/gemini-1.5-pro": (1.25, 5.00),
        }
        key = f"{self.provider}/{self.model}"
        if key in pricing:
            input_cost, output_cost = pricing[key]
            return (
                (self.input_tokens * input_cost / 1_000_000)
                + (self.output_tokens * output_cost / 1_000_000)
            )
        # Fallback estimate for unknown models (OpenRouter, etc.)
        return (self.total_tokens * 0.50) / 1_000_000


@dataclass
class LLMMessage:
    """A single message in an LLM conversation."""

    role: str  # "system", "user", "assistant"
    content: str


class LLMProvider(ABC):
    """Abstract interface for LLM providers.

    Implementations: OpenAI, Anthropic, Gemini, OpenRouter.
    """

    provider_name: str = "base"

    @abstractmethod
    async def generate(
        self,
        messages: list[LLMMessage],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate text completion from messages."""
        ...

    @abstractmethod
    async def generate_structured(
        self,
        messages: list[LLMMessage],
        model: str,
        response_schema: type[T],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> tuple[T, LLMResponse]:
        """Generate structured output conforming to a Pydantic schema.

        Returns (parsed_object, raw_response) tuple.
        """
        ...
