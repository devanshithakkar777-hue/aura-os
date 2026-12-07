"""Personal Assistant Agent: Everyday requests, organisation and planning. The default when no specialist fits."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='personal',
    name='Personal Assistant Agent',
    category='Personal operations',
    description='Everyday requests, organisation and planning. The default when no specialist fits.',
    keywords=["help", "plan", "idea", "personal", "life", "trip", "travel", "shopping", "organise my", "birthday", "gift", "home"],
    capabilities=["General help", "Everyday planning", "Organisation"],
    allowed_tools=["tasks.create_draft", "desktop.open", "files.read", "files.list"],
)
