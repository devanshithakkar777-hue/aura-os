"""Networking Agent: Professional outreach, contact management and follow-up preparation."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='networking',
    name='Networking Agent',
    category='Career',
    description='Professional outreach, contact management and follow-up preparation.',
    keywords=["network", "networking", "linkedin", "contact", "outreach", "follow up", "follow-up", "mentor", "connect", "introduction", "alumni", "coffee chat"],
    capabilities=["Draft outreach", "Manage contacts", "Plan follow-ups"],
    allowed_tools=["email.create_draft", "tasks.create_draft"],
)
