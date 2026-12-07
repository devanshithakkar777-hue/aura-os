import pytest

from backend.agents.registry import get_registry
from backend.orchestrator.planner import plan_route


@pytest.mark.parametrize("message,expected", [
    ("Help me prepare for my DBMS exam next week, syllabus is huge", "academic"),
    ("Find me AI research internships in Germany", "career"),
    ("Debug this Python error in my FastAPI repo", "developer"),
    ("Validate the go-to-market for BizIQ with customers", "founder"),
    ("Make a monthly budget for my stipend", "finance"),
    ("Draft an email to my professor", "communication"),
    ("Any hackathons or conferences this month?", "opportunity"),
    ("Explain German A2 grammar for revision", "learning"),
    ("hello there", "personal"),
])
def test_routes_to_expected_agent(message, expected):
    assert plan_route(get_registry(), message).primary == expected


def test_supporting_agents_for_mixed_request():
    r = plan_route(get_registry(), "Organise my research papers and startup priorities this week")
    involved = {r.primary, *r.supporting}
    assert len(involved) >= 2
    assert involved & {"research", "founder", "executive"}


def test_forced_and_mention_routing():
    reg = get_registry()
    assert plan_route(reg, "anything", forced_agent="security").primary == "security"
    assert plan_route(reg, "@finance what about this").primary == "finance"
    assert plan_route(reg, "anything", forced_agent="bogus").primary == "personal"
