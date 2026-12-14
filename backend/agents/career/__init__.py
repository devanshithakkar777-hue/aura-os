"""Career Agent: Internships, scholarships, graduate admissions and application tracking."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='career',
    name='Career Agent',
    category='Career',
    description='Internships, scholarships, graduate admissions and application tracking.',
    keywords=["internship", "research internship", "abroad", "germany", "job", "career", "cv", "resume", "interview", "application", "admission", "masters", "graduate", "offer", "recruiter", "daad", "sop", "lor", "placement"],
    capabilities=["Shortlist internships", "Tailor CVs", "Track applications", "Prepare interviews"],
    allowed_tools=["filesystem.search", "tasks.create_draft", "email.create_draft", "forms.submit", "browser.fetch", "doc.create", "sheet.create", "slides.create"],
)
