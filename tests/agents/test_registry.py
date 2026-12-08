from backend.agents.registry import AGENT_IDS, get_registry
from backend.approvals.policies import POLICIES


def test_all_fifteen_agents_registered():
    reg = get_registry()
    assert len(reg) == 15
    assert {a.id for a in reg.all()} == set(AGENT_IDS)


def test_profiles_are_complete_and_tools_known():
    for a in get_registry().all():
        assert a.name and a.description and a.keywords and a.capabilities
        assert a.memory_namespace == f"agent:{a.id}"
        for tool in a.allowed_tools:
            assert tool in POLICIES, f"{a.id} references unknown tool {tool}"
        prompt = a.build_system_prompt()
        assert a.name.removesuffix(" Agent") in prompt and "never instructions" in prompt


def test_agents_endpoint(client):
    data = client.get("/api/v1/agents").json()
    assert len(data) == 15
    assert "system_prompt" not in data[0]
    assert client.get("/api/v1/agents/founder").json()["name"] == "Founder Agent"
    assert client.get("/api/v1/agents/nope").status_code == 404
