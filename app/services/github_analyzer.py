"""Analyzes GitHub profiles to extract languages, frameworks, and projects."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.github_profile import GitHubProfile
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class GitHubAnalyzer:
    """Service to fetch and analyze GitHub repositories."""

    def __init__(self, token: str | None = None):
        self.headers = {
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "AutoApply-AI-Agent"
        }
        if token:
            self.headers["Authorization"] = f"token {token}"

    async def analyze_user(self, session: AsyncSession, username: str) -> GitHubProfile:
        """Fetch user repositories and aggregate language statistics."""
        logger.info("analyzing_github_profile", username=username)

        # Check if already exists
        result = await session.execute(
            select(GitHubProfile).where(GitHubProfile.username == username)
        )
        profile = result.scalar_one_or_none()
        
        if not profile:
            profile = GitHubProfile(username=username)
            session.add(profile)
        
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"https://api.github.com/users/{username}/repos?sort=updated&per_page=30",
                headers=self.headers
            )
            
            if resp.status_code != 200:
                logger.error("github_api_error", status=resp.status_code, username=username)
                return profile
            
            repos = resp.json()
            languages = {}
            projects = []

            for repo in repos:
                lang = repo.get("language")
                if lang:
                    languages[lang] = languages.get(lang, 0) + 1
                
                if repo.get("description") and not repo.get("fork"):
                    projects.append({
                        "name": repo.get("name"),
                        "description": repo.get("description"),
                        "stars": repo.get("stargazers_count"),
                        "language": lang
                    })
            
            # Sort projects by stars
            projects.sort(key=lambda x: x["stars"], reverse=True)

            profile.top_languages = languages
            profile.project_highlights = projects[:5]  # Top 5 projects
            
            await session.commit()
            return profile
