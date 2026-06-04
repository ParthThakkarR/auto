"""Ollama local provider implementation."""

import time
import httpx
from typing import Any
from pydantic import BaseModel

from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class OllamaProvider(LLMProvider):
    """Provider for local Ollama models."""

    provider_name = "ollama"

    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url

    async def generate(
        self,
        messages: list[LLMMessage],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> LLMResponse:
        start_time = time.time()
        
        formatted_messages = [
            {"role": msg.role, "content": msg.content} for msg in messages
        ]

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": model,
                    "messages": formatted_messages,
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens
                    }
                },
                timeout=120.0
            )
            resp.raise_for_status()
            data = resp.json()
            
            content = data["message"]["content"]
            eval_count = data.get("eval_count", 0)
            prompt_eval_count = data.get("prompt_eval_count", 0)

        latency_ms = int((time.time() - start_time) * 1000)

        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=model,
            input_tokens=prompt_eval_count,
            output_tokens=eval_count,
            total_tokens=prompt_eval_count + eval_count,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
        )

    async def generate_structured(
        self,
        messages: list[LLMMessage],
        model: str,
        response_schema: type[BaseModel],
        temperature: float = 0.1,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> tuple[BaseModel, LLMResponse]:
        """Ollama supports JSON mode via 'format': 'json' in newer versions."""
        start_time = time.time()
        
        # Inject schema instruction
        schema_json = response_schema.model_json_schema()
        system_msg = (
            f"You must respond in strict JSON format matching this schema:\n"
            f"{schema_json}\n"
            f"Do not include any markdown formatting like ```json."
        )
        
        formatted_messages = [{"role": "system", "content": system_msg}]
        formatted_messages.extend([
            {"role": msg.role, "content": msg.content} for msg in messages
        ])

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": model,
                    "messages": formatted_messages,
                    "format": "json",
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_tokens
                    }
                },
                timeout=120.0
            )
            resp.raise_for_status()
            data = resp.json()
            
            content = data["message"]["content"]
            eval_count = data.get("eval_count", 0)
            prompt_eval_count = data.get("prompt_eval_count", 0)

        latency_ms = int((time.time() - start_time) * 1000)

        # Parse JSON
        parsed = response_schema.model_validate_json(content)

        response = LLMResponse(
            content=content,
            provider=self.provider_name,
            model=model,
            input_tokens=prompt_eval_count,
            output_tokens=eval_count,
            total_tokens=prompt_eval_count + eval_count,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
        )
        return parsed, response
