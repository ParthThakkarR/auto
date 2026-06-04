"""FastAPI application initialization and routing."""

from fastapi import FastAPI, APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import lifespan, get_db_session
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

from fastapi.middleware.cors import CORSMiddleware

# Main app instance
app = FastAPI(
    title="AutoApply AI",
    description="Automated Resume Tailoring & Job Application Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Root router
api_router = APIRouter(prefix="/api/v1")

@api_router.get("/health")
async def health_check():
    """System health check endpoint."""
    return {"status": "healthy", "service": "autoapply"}


from app.api.routes import router as jobs_router
from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.settings import router as settings_router
from app.api.profile import router as profile_router
from app.api.apply import router as apply_router
from app.api.serve_pdf import router as serve_pdf_router

api_router.include_router(auth_router)
api_router.include_router(jobs_router)
api_router.include_router(health_router)
api_router.include_router(settings_router)
api_router.include_router(profile_router)
api_router.include_router(apply_router)
api_router.include_router(serve_pdf_router)

app.include_router(api_router)
