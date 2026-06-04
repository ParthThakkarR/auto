"""Background task management.

Provides async task execution for non-blocking operations
like recruiter discovery, document generation, and analytics.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class BackgroundTaskManager:
    """Manages async background tasks with error handling."""

    def __init__(self):
        self._tasks: dict[str, asyncio.Task] = {}

    def submit(
        self,
        name: str,
        coro: Coroutine[Any, Any, Any],
    ) -> asyncio.Task:
        """Submit a coroutine as a named background task.

        Non-blocking — the caller continues immediately.
        Used for recruiter discovery, bulk document generation, etc.
        """
        task = asyncio.create_task(self._run_with_logging(name, coro), name=name)
        self._tasks[name] = task
        logger.info("background_task_submitted", task_name=name)
        return task

    async def _run_with_logging(self, name: str, coro: Coroutine) -> Any:
        """Wrap coroutine with error logging."""
        try:
            result = await coro
            logger.info("background_task_completed", task_name=name)
            return result
        except asyncio.CancelledError:
            logger.warning("background_task_cancelled", task_name=name)
            raise
        except Exception as e:
            logger.error(
                "background_task_failed",
                task_name=name,
                error=str(e),
                error_type=type(e).__name__,
            )
            raise

    def cancel(self, name: str) -> bool:
        """Cancel a running background task."""
        task = self._tasks.get(name)
        if task and not task.done():
            task.cancel()
            return True
        return False

    def get_status(self, name: str) -> str:
        """Get status of a named task."""
        task = self._tasks.get(name)
        if task is None:
            return "unknown"
        if task.done():
            if task.cancelled():
                return "cancelled"
            if task.exception():
                return "failed"
            return "completed"
        return "running"

    @property
    def active_tasks(self) -> list[str]:
        """List names of currently running tasks."""
        return [
            name for name, task in self._tasks.items()
            if not task.done()
        ]


# Singleton instance
background_tasks = BackgroundTaskManager()
