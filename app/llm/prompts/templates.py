"""Prompt templates for resume analysis, JD analysis, resume tailoring,
cover letter generation, recruiter messages, and skill extraction.

Each function returns a list of LLMMessage objects ready for the router.
"""

from __future__ import annotations

from app.llm.base import LLMMessage


# ================================================================
# RESUME ANALYSIS
# ================================================================

def resume_analysis_prompt(resume_text: str) -> list[LLMMessage]:
    """Extract structured profile data from resume text."""
    return [
        LLMMessage(
            role="system",
            content=(
                "You are an expert resume parser. Extract structured information "
                "from the following resume. Be precise and comprehensive. "
                "Return valid JSON with these fields:\n"
                "- skills: list of technical and soft skills\n"
                "- projects: list of {name, description, technologies, highlights}\n"
                "- education: list of {institution, degree, field, year, gpa}\n"
                "- achievements: list of notable achievements\n"
                "- experience: list of {company, title, duration, description}\n"
                "- summary: a brief 2-sentence professional summary"
            ),
        ),
        LLMMessage(
            role="user",
            content=f"Parse this resume:\n\n{resume_text}",
        ),
    ]


# ================================================================
# JOB DESCRIPTION ANALYSIS
# ================================================================

def jd_analysis_prompt(description: str) -> list[LLMMessage]:
    """Extract structured requirements from a job description."""
    return [
        LLMMessage(
            role="system",
            content=(
                "You are an expert job description analyzer. Extract structured "
                "requirements from the following job description. Return valid JSON:\n"
                "- required_skills: list of must-have technical skills\n"
                "- preferred_skills: list of nice-to-have skills\n"
                "- experience: experience requirement as string (e.g., '0-2 years')\n"
                "- experience_years: numeric max years required (integer)\n"
                "- responsibilities: list of key responsibilities\n"
                "- keywords: list of important ATS keywords from the JD\n"
                "- education_requirements: list of education requirements\n"
                "- company_values: list of company values/culture hints mentioned"
            ),
        ),
        LLMMessage(
            role="user",
            content=f"Analyze this job description:\n\n{description}",
        ),
    ]


# ================================================================
# RESUME TAILORING
# ================================================================

def resume_tailoring_prompt(
    resume_text: str,
    job_description: str,
    matched_skills: list[str],
    missing_skills: list[str],
    jd_keywords: list[str],
    tailoring_rules: list[str],
    github_projects: str | None = None,
) -> list[LLMMessage]:
    """Generate a tailored resume based on JD analysis."""
    rules_text = "\n".join(f"- {r}" for r in tailoring_rules)

    github_text = ""
    if github_projects:
        github_text = f"\n\n## Available GitHub Projects:\n{github_projects}\n(You may selectively use these if they strongly match the JD)"

    return [
        LLMMessage(
            role="system",
            content=(
                "You are an expert resume tailor and ATS optimization specialist. "
                "Your job is to tailor the candidate's resume to match a specific "
                "job description.\n\n"
                "CRITICAL RULES — VIOLATIONS ARE UNACCEPTABLE:\n"
                f"{rules_text}\n\n"
                "What you CAN do:\n"
                "- Rewrite the professional summary to align with the target role\n"
                "- Reorder skills to place JD-relevant skills first\n"
                "- Reorder projects by relevance to the role\n"
                "- Enhance project/experience descriptions to emphasize relevant aspects\n"
                "- Naturally weave ATS keywords into existing descriptions\n"
                "- Adjust phrasing to mirror JD language\n\n"
                "FORMATTING INSTRUCTIONS:\n"
                "For projects and experience descriptions, format the output exactly as requested in the JSON schema. Do not use markdown headers or markdown bullets inside the strings, just plain text. Keep descriptions concise and impactful.\n\n"
                "Return valid JSON with these sections:\n"
                "- summary: tailored professional summary (3-4 sentences)\n"
                "- skills: reordered list of skills from the resume\n"
                "- projects: list of {name, description, technologies} reordered by relevance\n"
                "- experience: list of {company, title, duration, bullets} with enhanced descriptions\n"
                "- education: education section (unchanged)\n"
                "- keywords_injected: list of JD keywords naturally woven in\n"
                "- changes_made: list of specific changes made to the resume"
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"## Original Resume:\n{resume_text}\n\n"
                f"## Target Job Description:\n{job_description}\n\n"
                f"## Matched Skills: {', '.join(matched_skills)}\n"
                f"## Missing Skills (DO NOT fabricate): {', '.join(missing_skills)}\n"
                f"## Key JD Keywords to inject: {', '.join(jd_keywords)}"
                f"{github_text}\n\n"
                "Tailor the resume. Remember: NEVER fabricate anything (except using provided GitHub projects if relevant)."
            ),
        ),
    ]


# ================================================================
# HALLUCINATION DETECTION
# ================================================================

def hallucination_detection_prompt(
    original_resume: str,
    tailored_resume_json: str,
) -> list[LLMMessage]:
    """Detect if the tailored resume fabricates content not in the original."""
    return [
        LLMMessage(
            role="system",
            content=(
                "You are a strict resume auditor. Compare the tailored resume against "
                "the original resume and detect ANY fabrications.\n\n"
                "Check for:\n"
                "1. Skills listed in tailored but NOT in original\n"
                "2. Projects or internships that don't exist in original\n"
                "3. Work experience that was invented\n"
                "4. Exaggerated metrics or achievements not in original\n"
                "5. Technologies or tools not mentioned in original\n\n"
                "Return valid JSON:\n"
                "- passed: boolean (true if no fabrications found)\n"
                "- flags: list of {type, description, severity} for each issue\n"
                "- confidence: float 0.0-1.0 of your confidence in the audit\n"
                "- recommendation: string — 'approve', 'revise', or 'reject'"
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"## Original Resume:\n{original_resume}\n\n"
                f"## Tailored Resume (JSON):\n{tailored_resume_json}\n\n"
                "Audit this tailored resume for fabrications."
            ),
        ),
    ]


# ================================================================
# COVER LETTER GENERATION
# ================================================================

def cover_letter_prompt(
    candidate_name: str,
    company: str,
    role: str,
    job_description: str,
    matched_skills: list[str],
    projects: list[dict],
    length: str = "medium",
) -> list[LLMMessage]:
    """Generate a cover letter tailored to the job."""
    word_counts = {"short": 150, "medium": 250, "long": 400}
    target_words = word_counts.get(length, 250)

    project_text = "\n".join(
        f"- {p.get('name', 'Project')}: {p.get('description', '')}"
        for p in projects[:3]
    )

    return [
        LLMMessage(
            role="system",
            content=(
                f"You are a professional cover letter writer. Write a {length} cover "
                f"letter (~{target_words} words) that is personalized, compelling, "
                "and authentic.\n\n"
                "Guidelines:\n"
                "- Address the company by name\n"
                "- Reference specific requirements from the JD\n"
                "- Highlight 2-3 matching skills/projects\n"
                "- Show enthusiasm without being generic\n"
                "- Use a professional yet warm tone\n"
                "- Include a clear call to action\n"
                "- Do NOT use clichés like 'I am writing to express my interest'\n"
                "- Do NOT use AI buzzwords like 'delve', 'tapestry', 'testament'"
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"Write a {length} cover letter for:\n"
                f"Candidate: {candidate_name}\n"
                f"Company: {company}\n"
                f"Role: {role}\n"
                f"Matching Skills: {', '.join(matched_skills)}\n"
                f"Key Projects:\n{project_text}\n\n"
                f"Job Description:\n{job_description}"
            ),
        ),
    ]


# ================================================================
# RECRUITER MESSAGE GENERATION
# ================================================================

def recruiter_linkedin_prompt(
    candidate_name: str,
    recruiter_name: str,
    company: str,
    role: str,
    top_skill: str,
) -> list[LLMMessage]:
    """Generate a LinkedIn DM (≤300 characters)."""
    return [
        LLMMessage(
            role="system",
            content=(
                "Write a LinkedIn connection request message. "
                "MUST be ≤300 characters. Be concise, personal, and professional. "
                "No clichés. Mention the specific role and one relevant skill. "
                "Return ONLY the message text, no quotes."
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"From: {candidate_name}\n"
                f"To: {recruiter_name} at {company}\n"
                f"Role: {role}\n"
                f"Top Skill: {top_skill}"
            ),
        ),
    ]


def recruiter_email_prompt(
    candidate_name: str,
    recruiter_name: str,
    company: str,
    role: str,
    matched_skills: list[str],
    portfolio_url: str = "",
) -> list[LLMMessage]:
    """Generate a cold outreach email (≤150 words)."""
    return [
        LLMMessage(
            role="system",
            content=(
                "Write a cold outreach email to a recruiter. "
                "MUST be ≤150 words. Be professional, specific, and concise. "
                "Include a clear subject line. "
                "Mention 2-3 specific skills that match the role. "
                "Return format:\nSubject: ...\n\nBody text..."
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"From: {candidate_name}\n"
                f"To: {recruiter_name} at {company}\n"
                f"Role: {role}\n"
                f"Matching Skills: {', '.join(matched_skills[:3])}\n"
                f"Portfolio: {portfolio_url or 'N/A'}"
            ),
        ),
    ]


# ================================================================
# RECRUITER DISCOVERY
# ================================================================

def recruiter_discovery_prompt(
    company: str,
    job_description: str,
) -> list[LLMMessage]:
    """Extract recruiter/hiring manager hints from a JD."""
    return [
        LLMMessage(
            role="system",
            content=(
                "Analyze this job description and extract any mentions of:\n"
                "- Recruiter names or contacts\n"
                "- Hiring manager names\n"
                "- Team lead names\n"
                "- Email addresses\n"
                "- Department/team information\n\n"
                "Return valid JSON:\n"
                "- contacts: list of {name, title, email, linkedin_hint}\n"
                "- team_info: string describing the team\n"
                "- hiring_signals: list of useful context for outreach"
            ),
        ),
        LLMMessage(
            role="user",
            content=(
                f"Company: {company}\n\n"
                f"Job Description:\n{job_description}"
            ),
        ),
    ]


# ================================================================
# LEARNING RECOMMENDATIONS
# ================================================================

def learning_recommendation_prompt(
    missing_skills: list[dict],  # [{skill, frequency, trend}]
) -> list[LLMMessage]:
    """Generate learning recommendations based on skill gaps."""
    skills_text = "\n".join(
        f"- {s['skill']} (found in {s['frequency']} JDs, trend: {s.get('trend', 'stable')})"
        for s in missing_skills[:10]
    )

    return [
        LLMMessage(
            role="system",
            content=(
                "You are a career development advisor for CS/AI students. "
                "Based on the missing skills analysis, provide actionable "
                "learning recommendations.\n\n"
                "For each skill, suggest:\n"
                "- Priority level (HIGH/MEDIUM/LOW) based on frequency and demand\n"
                "- One specific free resource or course\n"
                "- One project idea to demonstrate the skill\n"
                "- Estimated time to learn basics\n\n"
                "Return valid JSON:\n"
                "- recommendations: list of {skill, priority, resource, project_idea, time_estimate}\n"
                "- weekly_focus: top 2-3 skills to focus on this week\n"
                "- long_term: skills to build over the next month"
            ),
        ),
        LLMMessage(
            role="user",
            content=f"Missing skills analysis:\n{skills_text}",
        ),
    ]
