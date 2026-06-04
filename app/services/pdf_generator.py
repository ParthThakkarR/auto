"""PDF generator — renders tailored resumes as ATS-friendly PDFs.

Uses WeasyPrint (HTML → PDF) with Jinja2 templates.
Output is single-column, standard fonts, semantic HTML.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from app.services.resume_tailor import TailoredResume
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class PDFGenerator:
    """Generate ATS-friendly PDF resumes from tailored content."""

    def __init__(self, template_dir: str = "app/templates"):
        self.template_dir = Path(template_dir)
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=True,
        )

    def generate_resume_pdf(
        self,
        tailored: TailoredResume,
        candidate_name: str,
        candidate_email: str,
        candidate_phone: str = "",
        github_url: str = "",
        linkedin_url: str = "",
        portfolio_url: str = "",
        output_path: str = "output.pdf",
    ) -> str:
        """Render tailored resume as PDF."""
        try:
            template = self.env.get_template("resume_template.html")
        except Exception:
            # Fallback to inline template if file not found
            html = self._generate_inline_html(
                tailored, candidate_name, candidate_email,
                candidate_phone, github_url, linkedin_url, portfolio_url,
            )
            return self._render_pdf(html, output_path)

        html = template.render(
            name=candidate_name,
            email=candidate_email,
            phone=candidate_phone,
            github=github_url,
            linkedin=linkedin_url,
            portfolio=portfolio_url,
            summary=tailored.summary,
            skills=tailored.skills,
            experience=tailored.experience,
            projects=tailored.projects,
            education=tailored.education,
        )

        return self._render_pdf(html, output_path)

    def generate_cover_letter_pdf(
        self,
        content: str,
        candidate_name: str,
        company: str,
        role: str,
        output_path: str = "cover_letter.pdf",
    ) -> str:
        """Render cover letter as PDF."""
        html = self._cover_letter_html(content, candidate_name, company, role)
        return self._render_pdf(html, output_path)

    def _render_pdf(self, html: str, output_path: str) -> str:
        """Render HTML to PDF using xhtml2pdf."""
        from xhtml2pdf import pisa

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w+b") as result_file:
            pisa_status = pisa.CreatePDF(html, dest=result_file)
            
        if pisa_status.err:
            logger.error("pdf_generation_failed", path=output_path)
            raise Exception("PDF generation failed using xhtml2pdf")

        logger.info("pdf_generated", path=output_path)
        return output_path

    def _generate_inline_html(
        self,
        tailored: TailoredResume,
        name: str,
        email: str,
        phone: str,
        github: str,
        linkedin: str,
        portfolio: str,
    ) -> str:
        """Fallback inline HTML template for resume generation."""

        # Build skills HTML
        skills_html = ""
        if tailored.skills:
            skills_html = ", ".join(tailored.skills)

        # Build experience HTML
        experience_html = ""
        for exp in tailored.experience:
            bullets = ""
            for b in (exp.bullets if hasattr(exp, 'bullets') else exp.get("bullets", []) if isinstance(exp, dict) else []):
                bullets += f"<li>{b}</li>"
            title = exp.title if hasattr(exp, 'title') else exp.get('title', '') if isinstance(exp, dict) else ''
            company = exp.company if hasattr(exp, 'company') else exp.get('company', '') if isinstance(exp, dict) else ''
            duration = exp.duration if hasattr(exp, 'duration') else exp.get('duration', '') if isinstance(exp, dict) else ''
            experience_html += f"""
            <div class="entry">
                <div class="entry-header">
                    <strong>{title}</strong> — {company}
                    <span class="date">{duration}</span>
                </div>
                <ul>{bullets}</ul>
            </div>"""

        # Build projects HTML
        projects_html = ""
        for proj in tailored.projects:
            if isinstance(proj, dict):
                name = proj.get('name', '')
                desc = proj.get('description', '')
                techs = proj.get('technologies', [])
            else:
                name = proj.name
                desc = proj.description
                techs = proj.technologies
            tech_str = ", ".join(techs) if isinstance(techs, list) else str(techs)
            projects_html += f"""
            <div class="entry">
                <div class="entry-header">
                    <strong>{name}</strong>
                </div>
                <p>{desc}</p>
                <p class="tech">Technologies: {tech_str}</p>
            </div>"""

        # Build education HTML
        education_html = ""
        for edu in tailored.education:
            if isinstance(edu, dict):
                degree = edu.get('degree', '')
                institution = edu.get('institution', '')
                year = edu.get('year', '')
                gpa = edu.get('gpa', '')
            else:
                degree = edu.degree
                institution = edu.institution
                year = edu.year
                gpa = edu.gpa
            education_html += f"""
                <div class="entry">
                    <strong>{degree}</strong> — {institution}
                    <span class="date">{year}</span>
                    {f"<p>GPA: {gpa}</p>" if gpa else ""}
                </div>"""

        # Contact links
        links = []
        if github:
            links.append(f'<a href="{github}">GitHub</a>')
        if linkedin:
            links.append(f'<a href="{linkedin}">LinkedIn</a>')
        if portfolio:
            links.append(f'<a href="{portfolio}">Portfolio</a>')
        links_html = " | ".join(links)

        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>

* {{ margin: 0; padding: 0; box-sizing: border-box; }}

body {{
    font-family: Arial, Helvetica, sans-serif;
    font-size: 10pt;
    line-height: 1.4;
    color: #1a1a1a;
    padding: 40px 50px;
    max-width: 8.5in;
}}

h1 {{
    font-size: 18pt;
    font-weight: 700;
    color: #111;
    margin-bottom: 4px;
}}

.contact {{
    font-size: 9pt;
    color: #444;
    margin-bottom: 2px;
}}

.contact a {{
    color: #2563eb;
    text-decoration: none;
}}

.links {{
    font-size: 9pt;
    margin-bottom: 16px;
}}

.links a {{
    color: #2563eb;
    text-decoration: none;
}}

h2 {{
    font-size: 12pt;
    font-weight: 700;
    color: #111;
    border-bottom: 1.5px solid #333;
    padding-bottom: 3px;
    margin-top: 14px;
    margin-bottom: 8px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

.entry {{
    margin-bottom: 10px;
}}

.entry-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
}}

.date {{
    font-size: 9pt;
    color: #666;
    white-space: nowrap;
}}

ul {{
    margin-left: 18px;
    margin-top: 3px;
}}

li {{
    margin-bottom: 2px;
}}

.tech {{
    font-size: 9pt;
    color: #555;
    margin-top: 2px;
}}

p {{
    margin-top: 3px;
}}
</style>
</head>
<body>
<h1>{name}</h1>
<div class="contact">{email}{f" | {phone}" if phone else ""}</div>
<div class="links">{links_html}</div>

<h2>Professional Summary</h2>
<p>{tailored.summary}</p>

<h2>Skills</h2>
<p>{skills_html}</p>

{"<h2>Experience</h2>" + experience_html if experience_html else ""}

<h2>Projects</h2>
{projects_html}

<h2>Education</h2>
{education_html}
</body>
</html>"""

    def _cover_letter_html(
        self,
        content: str,
        name: str,
        company: str,
        role: str,
    ) -> str:
        """Generate cover letter HTML."""
        paragraphs = content.strip().split("\n\n")
        body = "".join(f"<p>{p.strip()}</p>" for p in paragraphs if p.strip())

        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap');
body {{
    font-family: 'Inter', Arial, sans-serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #1a1a1a;
    padding: 60px;
    max-width: 8.5in;
}}
h1 {{ font-size: 14pt; margin-bottom: 20px; }}
p {{ margin-bottom: 12px; }}
.signature {{ margin-top: 30px; }}
</style>
</head>
<body>
<h1>Cover Letter — {role} at {company}</h1>
{body}
<div class="signature">
<p>Sincerely,<br><strong>{name}</strong></p>
</div>
</body>
</html>"""
