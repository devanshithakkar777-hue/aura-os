"""Communication Agent: Emails, messages, applications and drafts."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='communication',
    name='Communication Agent',
    category='Personal operations',
    description='Emails, messages, applications and drafts.',
    keywords=["email", "mail", "message", "reply", "draft", "write to", "letter", "cover letter", "send", "whatsapp", "announcement"],
    capabilities=["Draft emails and messages", "Rewrite tone", "Prepare application text"],
    allowed_tools=["email.create_draft", "email.send", "email.read", "doc.create", "sheet.create", "slides.create"],
)
