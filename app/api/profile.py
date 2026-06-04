"""Profile API — resume upload (PDF + text) and profile management."""

import io
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.dependencies import get_db_session
from app.api.deps import get_current_user
from app.models.user_profile import UserProfile
from app.config import get_settings
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/profile", tags=["Profile"])


class ProfileResponse(BaseModel):
    id: int
    name: str
    email: str
    phone: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    has_resume: bool = False
    resume_text_preview: str | None = None


class ResumeTextRequest(BaseModel):
    resume_text: str


@router.get("", response_model=ProfileResponse)
async def get_profile(
    current_user: UserProfile = Depends(get_current_user),
):
    """Get current user profile."""
    resume_preview = None
    if current_user.resume_text:
        resume_preview = current_user.resume_text[:500] + "..." if len(current_user.resume_text) > 500 else current_user.resume_text

    return ProfileResponse(
        id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        phone=current_user.phone,
        github_url=current_user.github_url,
        linkedin_url=current_user.linkedin_url,
        has_resume=bool(current_user.resume_text),
        resume_text_preview=resume_preview,
    )


@router.post("/resume")
async def upload_resume(
    file: UploadFile | None = File(None),
    resume_text: str | None = Form(None),
    current_user: UserProfile = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Upload master resume — accepts PDF file or raw text.
    
    If PDF: extracts text using PyPDF2 and saves both file and text.
    If text: saves directly to profile.
    """
    extracted_text = None

    if file and file.filename:
        # PDF upload
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files are supported")

        content = await file.read()
        
        # Save the PDF file
        settings = get_settings()
        output_dir = Path(settings.OUTPUT_DIR) / "master_resumes"
        output_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = output_dir / f"user_{current_user.id}_master.pdf"
        
        with open(pdf_path, "wb") as f:
            f.write(content)

        current_user.master_resume_path = str(pdf_path)

        # Extract text from PDF
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(io.BytesIO(content))
            pages_text = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    pages_text.append(text)
            extracted_text = "\n".join(pages_text).strip()
        except ImportError:
            # Fallback: try pdfplumber
            try:
                import pdfplumber
                with pdfplumber.open(io.BytesIO(content)) as pdf:
                    pages_text = []
                    for page in pdf.pages:
                        text = page.extract_text()
                        if text:
                            pages_text.append(text)
                    extracted_text = "\n".join(pages_text).strip()
            except ImportError:
                raise HTTPException(
                    status_code=500,
                    detail="No PDF reader available. Install PyPDF2: pip install PyPDF2"
                )

        if not extracted_text:
            raise HTTPException(status_code=400, detail="Could not extract text from PDF. The file may be image-based.")

        logger.info("resume_pdf_uploaded", user_id=current_user.id, chars=len(extracted_text))

    elif resume_text:
        # Direct text upload
        extracted_text = resume_text.strip()
        logger.info("resume_text_uploaded", user_id=current_user.id, chars=len(extracted_text))

    else:
        raise HTTPException(status_code=400, detail="Provide either a PDF file or resume text")

    # Save to profile
    current_user.resume_text = extracted_text
    session.add(current_user)
    await session.commit()

    # Extract structured profile data (skills, projects, etc.) via LLM
    skills_extracted = []
    try:
        from app.dependencies import container
        analyzer = container.resume_analyzer

        profile = await analyzer.extract_profile(extracted_text, session)
        current_user.skills = profile.skills
        current_user.projects = profile.projects
        current_user.education = profile.education
        current_user.achievements = profile.achievements
        session.add(current_user)
        await session.commit()

        skills_extracted = profile.skills
        logger.info(
            "resume_profile_extracted",
            user_id=current_user.id,
            skills=len(profile.skills),
            projects=len(profile.projects),
        )

        # Generate embeddings for semantic matching
        try:
            await analyzer.generate_embeddings(extracted_text, current_user.id)
        except Exception as emb_err:
            logger.warning("resume_embedding_failed", error=str(emb_err))

    except Exception as e:
        logger.warning("resume_extraction_failed", error=str(e))

    return {
        "status": "success",
        "message": "Master resume saved successfully",
        "chars_extracted": len(extracted_text),
        "skills_extracted": skills_extracted,
        "preview": extracted_text[:300] + "..." if len(extracted_text) > 300 else extracted_text,
    }


@router.get("/resume-text")
async def get_resume_text(
    current_user: UserProfile = Depends(get_current_user),
):
    """Get the full resume text for the current user."""
    if not current_user.resume_text:
        raise HTTPException(status_code=404, detail="No resume uploaded yet")
    
    return {
        "resume_text": current_user.resume_text,
        "has_pdf": bool(current_user.master_resume_path),
    }
