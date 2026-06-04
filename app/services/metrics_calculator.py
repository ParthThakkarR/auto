"""Metrics calculator — replaces fake ATS scores with measurable metrics.

Calculates:
  - Keyword Coverage %: JD keywords found in resume / total JD keywords
  - Skill Coverage %: required skills matched / total required skills
  - Formatting Compliance: rules-based check (7 criteria)
  - Missing Requirements: specific JD requirements not addressed
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.jd_analyzer import JDAnalysis
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


# ATS formatting rules
FORMATTING_RULES = [
    ("has_standard_headings", "Uses standard section headings"),
    ("no_images_detected", "No image references detected"),
    ("has_contact_info", "Contains contact information"),
    ("reasonable_length", "Resume is 1-2 pages in length"),
    ("uses_bullet_points", "Uses bullet points for descriptions"),
    ("no_tables_or_columns", "Avoids complex multi-column layouts"),
    ("has_dates", "Includes dates for experience/education"),
]


@dataclass
class MetricsResult:
    """Measurable resume quality metrics."""
    keyword_coverage: float = 0.0      # 0.0–1.0
    skill_coverage: float = 0.0        # 0.0–1.0
    formatting_compliance: float = 0.0  # 0.0–1.0
    missing_requirements: list[str] = field(default_factory=list)
    formatting_details: dict[str, bool] = field(default_factory=dict)
    keyword_details: dict[str, bool] = field(default_factory=dict)


class MetricsCalculator:
    """Calculate measurable, non-fabricated resume quality metrics."""

    def calculate(
        self,
        tailored_resume_text: str,
        jd_analysis: JDAnalysis,
        matched_skills: list[str] | None = None,
    ) -> MetricsResult:
        """Calculate all metrics for a tailored resume against a JD."""

        keyword_coverage, keyword_details = self._keyword_coverage(
            tailored_resume_text, jd_analysis.keywords
        )
        skill_coverage = self._skill_coverage(
            tailored_resume_text, jd_analysis.required_skills, matched_skills
        )
        formatting_compliance, formatting_details = self._formatting_compliance(
            tailored_resume_text
        )
        missing_requirements = self._missing_requirements(
            tailored_resume_text, jd_analysis
        )

        result = MetricsResult(
            keyword_coverage=round(keyword_coverage, 3),
            skill_coverage=round(skill_coverage, 3),
            formatting_compliance=round(formatting_compliance, 3),
            missing_requirements=missing_requirements,
            formatting_details=formatting_details,
            keyword_details=keyword_details,
        )

        logger.info(
            "metrics_calculated",
            keyword_cov=f"{keyword_coverage:.1%}",
            skill_cov=f"{skill_coverage:.1%}",
            formatting=f"{formatting_compliance:.1%}",
            missing=len(missing_requirements),
        )

        return result

    def _keyword_coverage(
        self,
        resume_text: str,
        jd_keywords: list[str],
    ) -> tuple[float, dict[str, bool]]:
        """Percentage of JD keywords found in the tailored resume."""
        if not jd_keywords:
            return 1.0, {}

        resume_lower = resume_text.lower()
        details = {}
        found = 0

        for keyword in jd_keywords:
            present = keyword.lower() in resume_lower
            details[keyword] = present
            if present:
                found += 1

        return found / len(jd_keywords), details

    def _skill_coverage(
        self,
        resume_text: str,
        required_skills: list[str],
        matched_skills: list[str] | None = None,
    ) -> float:
        """Percentage of required skills explicitly listed in resume."""
        if not required_skills:
            return 1.0

        if matched_skills is not None:
            return len(matched_skills) / len(required_skills)

        resume_lower = resume_text.lower()
        found = sum(1 for s in required_skills if s.lower() in resume_lower)
        return found / len(required_skills)

    def _formatting_compliance(
        self,
        resume_text: str,
    ) -> tuple[float, dict[str, bool]]:
        """Check ATS formatting rules (7 criteria)."""
        details = {}

        # 1. Standard headings
        standard_headings = [
            "experience", "education", "skills", "projects",
            "summary", "objective", "work experience",
        ]
        has_headings = any(h in resume_text.lower() for h in standard_headings)
        details["has_standard_headings"] = has_headings

        # 2. No image references
        image_indicators = ["<img", ".png", ".jpg", ".jpeg", ".gif", "[image]"]
        no_images = not any(ind in resume_text.lower() for ind in image_indicators)
        details["no_images_detected"] = no_images

        # 3. Contact info
        has_contact = ("@" in resume_text) or ("phone" in resume_text.lower())
        details["has_contact_info"] = has_contact

        # 4. Reasonable length (300-3000 words)
        word_count = len(resume_text.split())
        details["reasonable_length"] = 300 <= word_count <= 3000

        # 5. Bullet points
        bullet_chars = ["•", "-", "–", "→", "✓", "*"]
        has_bullets = any(c in resume_text for c in bullet_chars)
        details["uses_bullet_points"] = has_bullets

        # 6. No complex layouts (heuristic: no excessive whitespace patterns)
        lines = resume_text.split("\n")
        multi_column = sum(1 for line in lines if line.count("    ") > 2)
        details["no_tables_or_columns"] = multi_column < len(lines) * 0.1

        # 7. Has dates
        import re
        date_pattern = r'\b(20\d{2}|19\d{2})\b'
        has_dates = bool(re.search(date_pattern, resume_text))
        details["has_dates"] = has_dates

        passed = sum(1 for v in details.values() if v)
        compliance = passed / len(details)

        return compliance, details

    def _missing_requirements(
        self,
        resume_text: str,
        jd_analysis: JDAnalysis,
    ) -> list[str]:
        """Identify specific JD requirements not addressed in resume."""
        resume_lower = resume_text.lower()
        missing = []

        # Check required skills
        for skill in jd_analysis.required_skills:
            if skill.lower() not in resume_lower:
                missing.append(f"Skill: {skill}")

        # Check education requirements
        for edu in jd_analysis.education_requirements:
            if edu.lower() not in resume_lower:
                missing.append(f"Education: {edu}")

        # Check key responsibilities (simplified check)
        for resp in jd_analysis.responsibilities[:5]:
            # Extract key phrases (3+ word chunks)
            words = resp.lower().split()
            if len(words) >= 3:
                key_phrase = " ".join(words[:3])
                if key_phrase not in resume_lower:
                    # Check for any word overlap
                    overlap = sum(1 for w in words if w in resume_lower and len(w) > 3)
                    if overlap < len(words) * 0.3:
                        missing.append(f"Responsibility: {resp[:80]}...")

        return missing[:10]  # Cap at 10 most important
