"""Health checks and monitoring utilities."""

from __future__ import annotations

from datetime import datetime

from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


async def check_database_health(session_factory) -> dict:
    """Check database connectivity."""
    try:
        async with session_factory() as session:
            await session.execute("SELECT 1")
        return {"status": "healthy", "checked_at": datetime.utcnow().isoformat()}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e), "checked_at": datetime.utcnow().isoformat()}


async def check_vector_db_health(vector_store) -> dict:
    """Check vector database connectivity."""
    try:
        collections = await vector_store.list_collections()
        return {
            "status": "healthy",
            "collections": len(collections),
            "checked_at": datetime.utcnow().isoformat(),
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e), "checked_at": datetime.utcnow().isoformat()}


def get_system_health() -> dict:
    """Return overall system health summary."""
    return {
        "service": "autoapply",
        "version": "1.0.0",
        "status": "running",
        "timestamp": datetime.utcnow().isoformat(),
    }
