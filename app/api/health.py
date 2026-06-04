"""Health check endpoints for backend validation."""

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.dependencies import get_db_session
from app.config import get_settings

router = APIRouter(prefix="/health", tags=["health"])

@router.get("")
async def aggregate_health(db: AsyncSession = Depends(get_db_session)):
    """Aggregate health check for all external dependencies."""
    settings = get_settings()
    
    # 1. DB
    db_status = "down"
    try:
        await db.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        pass
        
    # 2. Redis & Celery (ping Redis as proxy for Celery broker)
    redis_status = "down"
    try:
        from app.workers.celery_app import celery_app
        # Simplest way to check redis async without raw redis client is just to ping HTTP via httpx or assume if broker URL is parsed
        # Since we use celery with redis broker, let's ping redis directly if possible, or just check broker connection
        with celery_app.connection() as conn:
            conn.connect()
            redis_status = "ok"
    except Exception:
        pass

    # 3. Qdrant
    qdrant_status = "down"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.QDRANT_URL}/healthz", timeout=2.0)
            if resp.status_code == 200:
                qdrant_status = "ok"
    except Exception:
        pass

    # 4. Ollama
    ollama_status = "down"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get("http://localhost:11434/", timeout=2.0)
            if resp.status_code == 200:
                ollama_status = "ok"
    except Exception:
        pass

    overall_status = "ok" if all(s == "ok" for s in [db_status, redis_status, qdrant_status, ollama_status]) else "degraded"

    return {
        "status": overall_status,
        "database": db_status,
        "redis": redis_status,
        "qdrant": qdrant_status,
        "ollama": ollama_status,
        "celery": redis_status  # Tied to Redis broker for now
    }

@router.get("/db")
async def health_db(db: AsyncSession = Depends(get_db_session)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "database"}
    except Exception as e:
        return {"status": "error", "service": "database", "message": str(e)}

@router.get("/redis")
async def health_redis():
    try:
        from app.workers.celery_app import celery_app
        with celery_app.connection() as conn:
            conn.connect()
        return {"status": "ok", "service": "redis"}
    except Exception as e:
        return {"status": "error", "service": "redis", "message": str(e)}

@router.get("/qdrant")
async def health_qdrant():
    settings = get_settings()
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.QDRANT_URL}/healthz", timeout=2.0)
            resp.raise_for_status()
        return {"status": "ok", "service": "qdrant"}
    except Exception as e:
        return {"status": "error", "service": "qdrant", "message": str(e)}

@router.get("/ollama")
async def health_ollama():
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get("http://localhost:11434/", timeout=2.0)
            resp.raise_for_status()
        return {"status": "ok", "service": "ollama"}
    except Exception as e:
        return {"status": "error", "service": "ollama", "message": str(e)}
