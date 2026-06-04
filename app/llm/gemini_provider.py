"""Google Gemini LLM provider implementation."""

from __future__ import annotations

import json
import time
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.infrastructure.retry import retry_llm_call
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class GeminiProvider(LLMProvider):
    """Google Gemini API provider."""

    provider_name = "gemini"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for Gemini provider")
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        self._genai = genai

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

        config_args = {
            "temperature": temperature,
            "max_output_tokens": 8192,
        }
        if kwargs.get("response_mime_type"):
            config_args["response_mime_type"] = kwargs.get("response_mime_type")

        gen_config = self._genai.GenerationConfig(**config_args)

        gen_model = self._genai.GenerativeModel(
            model_name=model,
            generation_config=gen_config,
        )

        # Build conversation from messages
        system_instruction = ""
        parts = []
        for m in messages:
            if m.role == "system":
                system_instruction += m.content + "\n"
            elif m.role == "user":
                parts.append({"role": "user", "parts": [m.content]})
            elif m.role == "assistant":
                parts.append({"role": "model", "parts": [m.content]})

        if system_instruction:
            gen_model = self._genai.GenerativeModel(
                model_name=model,
                system_instruction=system_instruction.strip(),
                generation_config=gen_config,
            )

        safety_settings = {
            self._genai.types.HarmCategory.HARM_CATEGORY_HARASSMENT: self._genai.types.HarmBlockThreshold.BLOCK_NONE,
            self._genai.types.HarmCategory.HARM_CATEGORY_HATE_SPEECH: self._genai.types.HarmBlockThreshold.BLOCK_NONE,
            self._genai.types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: self._genai.types.HarmBlockThreshold.BLOCK_NONE,
            self._genai.types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: self._genai.types.HarmBlockThreshold.BLOCK_NONE,
        }

        response = await gen_model.generate_content_async(
            parts, 
            safety_settings=safety_settings
        )
        latency_ms = int((time.monotonic() - start) * 1000)

        # Extract token counts
        usage = getattr(response, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", 0) if usage else 0
        output_tokens = getattr(usage, "candidates_token_count", 0) if usage else 0

        return LLMResponse(
            content=response.text or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            model=model,
            provider=self.provider_name,
            latency_ms=latency_ms,
        )

    @retry_llm_call(max_attempts=3)
    async def generate_structured(
        self,
        messages: list[LLMMessage],
        model: str,
        response_schema: type[T],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> tuple[T, LLMResponse]:
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)

        enhanced_messages = list(messages)
        enhanced_messages.append(
            LLMMessage(
                role="user",
                content=(
                    f"Respond ONLY with valid JSON matching this schema. "
                    f"No markdown wrapping:\n{schema_json}"
                ),
            )
        )

        response = await self.generate(
            messages=enhanced_messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            response_mime_type="application/json"
        )

        content = response.content.strip()
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1])

        parsed = response_schema.model_validate_json(content)
        return parsed, response
