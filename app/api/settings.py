"""Settings API — manage accepted roles, excluded keywords, and preferences."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.dependencies import get_db_session
from app.api.deps import get_current_user
from app.models.user_profile import UserProfile
from app.config import get_static_config
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/settings", tags=["Settings"])


class SettingsResponse(BaseModel):
    accepted_roles: list[str]
    rejected_keywords: list[str]
    max_experience_years: int


class SettingsUpdate(BaseModel):
    accepted_roles: list[str] | None = None
    rejected_keywords: list[str] | None = None
    max_experience_years: int | None = None


@router.get("", response_model=SettingsResponse)
async def get_settings(
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Get current filter settings. Falls back to config.yaml defaults if user hasn't customized."""
    static_config = get_static_config()

    accepted_roles = current_user.accepted_roles if current_user.accepted_roles else static_config.accepted_roles
    rejected_keywords = current_user.rejected_keywords if current_user.rejected_keywords else static_config.rejected_title_keywords
    max_exp = current_user.max_experience_years if current_user.max_experience_years is not None else static_config.max_experience_years

    return SettingsResponse(
        accepted_roles=accepted_roles,
        rejected_keywords=rejected_keywords,
        max_experience_years=max_exp,
    )


@router.put("", response_model=SettingsResponse)
async def update_settings(
    data: SettingsUpdate,
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Update filter settings for the current user."""
    if data.accepted_roles is not None:
        current_user.accepted_roles = data.accepted_roles
    if data.rejected_keywords is not None:
        current_user.rejected_keywords = data.rejected_keywords
    if data.max_experience_years is not None:
        current_user.max_experience_years = data.max_experience_years

    session.add(current_user)
    await session.commit()
    await session.refresh(current_user)

    logger.info(
        "settings_updated",
        user_id=current_user.id,
        roles=len(current_user.accepted_roles or []),
        keywords=len(current_user.rejected_keywords or []),
    )

    static_config = get_static_config()
    return SettingsResponse(
        accepted_roles=current_user.accepted_roles or static_config.accepted_roles,
        rejected_keywords=current_user.rejected_keywords or static_config.rejected_title_keywords,
        max_experience_years=current_user.max_experience_years if current_user.max_experience_years is not None else static_config.max_experience_years,
    )
