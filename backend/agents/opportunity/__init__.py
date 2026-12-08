"""Opportunity Agent: Competitions, hackathons, conferences, scholarships and events."""
from backend.agents.base import AgentProfile

PROFILE = AgentProfile(
    id='opportunity',
    name='Opportunity Agent',
    category='Career',
    description='Competitions, hackathons, conferences, scholarships and events.',
    keywords=["hackathon", "competition", "conference", "scholarship", "fellowship", "event", "events", "grant", "summit", "olympiad", "challenge", "opportunity", "opportunities"],
    capabilities=["Find opportunities", "Track deadlines", "Assess fit"],
    allowed_tools=["browser.search", "tasks.create_draft", "browser.fetch", "browser.render"],
)
