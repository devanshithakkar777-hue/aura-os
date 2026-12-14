"""Executive Agent: Schedule, daily priorities and cross-agent coordination."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='executive',
    name='Executive Agent',
    category='Personal operations',
    description='Schedule, daily priorities and cross-agent coordination.',
    keywords=["schedule", "calendar", "meeting", "priorities", "priority", "week", "weekly", "today", "tomorrow", "plan my", "agenda", "deadline", "organise", "organize", "time block"],
    capabilities=["Plan days and weeks", "Set priorities", "Coordinate agents"],
    allowed_tools=["calendar.read", "calendar.create_event", "tasks.create_draft", "mission.checkpoint", "files.list", "doc.create", "sheet.create", "slides.create"],
)
