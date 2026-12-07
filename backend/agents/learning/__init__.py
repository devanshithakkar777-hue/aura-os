"""Learning Agent: Personalised learning plans, German language progression, technical concepts and revision."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='learning',
    name='Learning Agent',
    category='Education',
    description='Personalised learning plans, German language progression, technical concepts and revision.',
    keywords=["learn", "learning", "german", "deutsch", "language", "concept", "explain", "tutorial", "revise", "revision", "flashcard", "practice", "understand", "course plan", "a1", "a2", "b1"],
    capabilities=["Build learning plans", "Track German progress", "Explain technical concepts", "Spaced revision"],
    allowed_tools=["tasks.create_draft", "browser.fetch"],
)
