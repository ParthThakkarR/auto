"""Test script for Ollama fallback execution.

Usage:
  python -m tests.validate_ollama_fallback
"""

import asyncio
from app.llm.router import LLMRouter, LLMMessage
from app.config import get_settings
from app.database import async_session_factory
from pydantic import BaseModel
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class MockSchema(BaseModel):
    result: str

async def run_test():
    settings = get_settings()
    
    # 1. Intentionally disable Gemini/OpenAI
    settings.OPENAI_API_KEY = "invalid_key"
    settings.GEMINI_API_KEY = "invalid_key"
    settings.LLM_ANALYSIS_MODEL = "openai/gpt-4o-mini"
    
    router = LLMRouter(settings)
    
    messages = [LLMMessage(role="user", content="Hello, this is a test.")]
    
    async with async_session_factory() as session:
        try:
            logger.info("starting_fallback_test")
            # If openai key is invalid, generation should fail and fallback to Ollama
            response = await router.generate(
                task="analysis",
                messages=messages,
                db_session=session
            )
            
            logger.info("fallback_test_complete", model_used=response.model)
            print(f"Fallback successful. Model used: {response.model}")
            assert response.model == settings.OLLAMA_ANALYSIS_MODEL
            
        except Exception as e:
            logger.error("fallback_test_failed", error=str(e))
            print("Fallback validation failed. Is Ollama running?")

if __name__ == "__main__":
    asyncio.run(run_test())
