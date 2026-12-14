"""Academic Agent: Syllabus tracking, exam preparation, assignments, CGPA calculations and academic planning at MIT-WPU."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='academic',
    name='Academic Agent',
    category='Education',
    description='Syllabus tracking, exam preparation, assignments, CGPA calculations and academic planning at MIT-WPU.',
    keywords=["exam", "syllabus", "assignment", "cgpa", "gpa", "semester", "lecture", "course", "university", "college", "study", "quiz", "marks", "grade", "mit-wpu", "professor", "viva", "practical"],
    capabilities=["Track syllabus progress", "Plan exam revision", "Break down assignments", "Calculate CGPA"],
    allowed_tools=["filesystem.search", "tasks.create_draft", "files.read", "files.list", "doc.create", "sheet.create", "slides.create"],
)
