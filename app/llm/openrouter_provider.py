"""OpenRouter LLM provider — access any model via a single API."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.infrastructure.retry import retry_llm_call
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class OpenRouterProvider(LLMProvider):
    """OpenRouter API provider — unified access to 100+ models."""

    provider_name = "openrouter"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY is required for OpenRouter provider")
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )

    @retry_llm_call(max_attempts=3)
    async def generate(
        self,
        messages: list[LLMMessage],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> LLMResponse:
        start = time.monotonic()

        response = await self.client.chat.completions.create(
            model=model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )

        latency_ms = int((time.monotonic() - start) * 1000)
        usage = response.usage

        return LLMResponse(
            content=response.choices[0].message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            model=model,
            provider=self.provider_name,
            latency_ms=latency_ms,
        )

    @retry_llm_call(max_attempts=3)
    async def generate_structured(
        self,
        messages: list[LLMMessage],
        model: str,
        response_schema: type[BaseModel],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> tuple[BaseModel, LLMResponse]:
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)

        enhanced_messages = list(messages)
        # Prepend schema instruction
        if enhanced_messages and enhanced_messages[0].role == "system":
            enhanced_messages[0] = LLMMessage(
                role="system",
                content=(
                    f"{enhanced_messages[0].content}\n\n"
                    f"Respond ONLY with valid JSON matching this schema:\n{schema_json}"
                ),
            )
        else:
            enhanced_messages.insert(
                0,
                LLMMessage(
                    role="system",
                    content=f"Respond with valid JSON matching: {schema_json}",
                ),
            )

        response = await self.generate(
            messages=enhanced_messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = response.content.strip()
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1])

        parsed = response_schema.model_validate_json(content)
        return parsed, response
