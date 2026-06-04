"""OpenAI LLM provider implementation."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.infrastructure.retry import retry_llm_call
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class OpenAIProvider(LLMProvider):
    """OpenAI API provider (GPT-4o, GPT-4o-mini, etc.)."""

    provider_name = "openai"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAI provider")
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key)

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
        start = time.monotonic()

        # Use JSON mode with schema instruction
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
        system_msg = messages[0] if messages and messages[0].role == "system" else None

        enhanced_messages = []
        if system_msg:
            enhanced_messages.append({
                "role": "system",
                "content": (
                    f"{system_msg.content}\n\n"
                    f"You MUST respond with valid JSON matching this schema:\n"
                    f"```json\n{schema_json}\n```"
                ),
            })
            enhanced_messages.extend(
                {"role": m.role, "content": m.content} for m in messages[1:]
            )
        else:
            enhanced_messages = [
                {"role": "system", "content": f"Respond with valid JSON matching: {schema_json}"},
                *[{"role": m.role, "content": m.content} for m in messages],
            ]

        response = await self.client.chat.completions.create(
            model=model,
            messages=enhanced_messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            **kwargs,
        )

        latency_ms = int((time.monotonic() - start) * 1000)
        usage = response.usage
        content = response.choices[0].message.content or "{}"

        raw_response = LLMResponse(
            content=content,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            model=model,
            provider=self.provider_name,
            latency_ms=latency_ms,
        )

        parsed = response_schema.model_validate_json(content)
        return parsed, raw_response
