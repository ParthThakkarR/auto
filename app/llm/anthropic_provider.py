"""Anthropic LLM provider implementation."""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.infrastructure.retry import retry_llm_call
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class AnthropicProvider(LLMProvider):
    """Anthropic API provider (Claude Sonnet, Haiku, etc.)."""

    provider_name = "anthropic"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for Anthropic provider")
        from anthropic import AsyncAnthropic
        self.client = AsyncAnthropic(api_key=api_key)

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

        # Anthropic separates system message from conversation
        system_content = ""
        conv_messages = []
        for m in messages:
            if m.role == "system":
                system_content += m.content + "\n"
            else:
                conv_messages.append({"role": m.role, "content": m.content})

        # Ensure conversation starts with user message
        if not conv_messages or conv_messages[0]["role"] != "user":
            conv_messages.insert(0, {"role": "user", "content": "Please proceed."})

        response = await self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_content.strip() if system_content else "",
            messages=conv_messages,
            temperature=temperature,
        )

        latency_ms = int((time.monotonic() - start) * 1000)

        content = ""
        for block in response.content:
            if hasattr(block, "text"):
                content += block.text

        return LLMResponse(
            content=content,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            total_tokens=response.usage.input_tokens + response.usage.output_tokens,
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

        # Add schema instruction to messages
        enhanced_messages = list(messages)
        enhanced_messages.append(
            LLMMessage(
                role="user",
                content=(
                    f"Respond ONLY with valid JSON matching this schema. "
                    f"No markdown, no explanation:\n```json\n{schema_json}\n```"
                ),
            )
        )

        response = await self.generate(
            messages=enhanced_messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        # Extract JSON from response (handle potential markdown wrapping)
        content = response.content.strip()
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1])

        parsed = response_schema.model_validate_json(content)
        return parsed, response
