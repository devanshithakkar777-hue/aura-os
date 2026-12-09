"""Productivity Agent: Tasks, habits, focus sessions and progress tracking."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='productivity',
    name='Productivity Agent',
    category='Personal operations',
    description='Tasks, habits, focus sessions and progress tracking.',
    keywords=["task", "tasks", "todo", "to-do", "habit", "habits", "focus", "pomodoro", "procrastinate", "productivity", "routine", "goal", "goals", "progress", "checklist", "remind"],
    capabilities=["Manage tasks", "Build habits", "Run focus sessions", "Review progress"],
    allowed_tools=["tasks.create_draft", "desktop.launch"],
)
