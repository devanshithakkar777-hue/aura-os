"""Milestone 5: World Model, Skill Forge, Agent Studio, Workspaces, Dream Engine, Evolution,
Simulation Lab and Transparency."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore
from backend.missions.models import MissionIn
from backend.models.base import ModelResponse
from backend.studio.agents import CustomAgentIn
from backend.workspaces.service import WorkspaceIn
from backend.world.model import EntityIn, RelationIn


class Router:
    def __init__(self, extract: dict | None = None, provider: str = "fake") -> None:
        self.extract, self.provider, self.calls = extract, provider, []

    def chat(self, system, messages):
        self.calls.append((system, messages))
        if "You plan missions" in system:
            return ModelResponse(text="not json", provider=self.provider, model="m")
        if "Extract people" in system:
            return ModelResponse(text=json.dumps(self.extract or {}), provider=self.provider, model="m")
        return ModelResponse(text="Deliverable. " + "x" * 300, provider=self.provider, model="m")

    def status(self):
        return {"active": self.provider}


def make(settings, router=None):
    return build_container(settings, router=router or Router(),
                           secrets=SecretStore(settings.profile_id, use_keyring=False), threaded_missions=False)


@pytest.fixture
def ct(settings):
    return make(settings)


@pytest.fixture
def api(ct):
    with TestClient(create_app(ct)) as c:
        yield c


def chat(api, text, cid=None):
    r = api.post("/api/v1/chat", json={"message": text, "conversation_id": cid})
    assert r.status_code == 200, r.text
    return r.json()


# ---- Agent Studio ----------------------------------------------------------------------------
def test_custom_agent_routes_persists_and_cannot_get_dangerous_tools(settings, ct, api):
    r = api.post("/api/v1/studio/agents", json={"name": "Thesis Coach", "description": "Helps with my thesis",
                                                "keywords": ["thesis", "dissertation"], "allowed_tools": ["files.read"],
                                                "instructions": "Be concise."})
    assert r.status_code == 201, r.text
    assert r.json()["id"] == "custom_thesis_coach"
    res = chat(api, "Help me outline my thesis chapters")
    assert res["route"]["primary"] == "custom_thesis_coach"
    assert "Be concise." in ct.router.calls[-1][0]
    bad = api.post("/api/v1/studio/agents", json={"name": "Shell Bot", "description": "Runs commands",
                                                  "allowed_tools": ["terminal.execute"]})
    assert bad.status_code == 422
    for t in ("email.send", "payments.purchase", "github.modify", "forms.submit"):
        with pytest.raises(ValueError):
            CustomAgentIn(name="X agent", description="nope nope", allowed_tools=[t])
    # Survives a restart (new container over the same database), and a fresh container elsewhere
    # does not see it (registries are per container).
    again = make(settings)
    assert again.registry.is_custom("custom_thesis_coach")
    assert api.delete("/api/v1/studio/agents/custom_thesis_coach").status_code == 200
    assert api.delete("/api/v1/studio/agents/research").status_code == 400  # built-ins cannot be removed
    assert not make(settings).registry.maybe_get("custom_thesis_coach")


def test_custom_agent_tools_still_need_approval(ct):
    prof = ct.studio.create(CustomAgentIn(name="Cleaner", description="Tidies files",
                                          allowed_tools=["files.delete"]))
    assert ct.broker.evaluate(prof, "files.delete").decision == "queue"


# ---- World Model -----------------------------------------------------------------------------
def test_world_context_only_uses_confirmed_entities(ct, api):
    priya = ct.world.upsert(EntityIn(type="person", name="Priya", notes="BizIQ co-founder"))
    biziq = ct.world.upsert(EntityIn(type="project", name="BizIQ"))
    ct.world.relate(RelationIn(source_id=priya["id"], target_id=biziq["id"], kind="works_on"))
    ct.world.upsert(EntityIn(type="person", name="Rahul"), source="model", confirmed=False)
    res = chat(api, "Draft a note to Priya and Rahul about next week")
    system = ct.router.calls[-1][0]
    assert "person Priya: BizIQ co-founder (works on BizIQ)" in system
    assert "Rahul" not in system.split("confirmed by the user")[-1].split("\n\n")[0]
    why = res["assistant_message"]["meta"]["why"]
    assert why["world"] and why["route_reason"] and why["model"] == "m"


def test_world_extract_drops_names_not_in_messages(settings):
    router = Router(extract={"entities": [{"type": "person", "name": "Meera", "notes": "mentor"},
                                          {"type": "person", "name": "Elon Musk"},
                                          {"type": "project", "name": "UDAAN"}],
                             "relations": [{"source": "Meera", "target": "UDAAN", "kind": "related_to"}]})
    ct = make(settings, router)
    ct.supervisor.handle(__import__("backend.orchestrator.state", fromlist=["TurnInput"]).TurnInput(
        message="My mentor Meera reviewed UDAAN today"))
    out = ct.world.extract(ct.router)
    names = {e["name"]: e for e in ct.world.list()}
    assert out["added"] == 2 and "Elon Musk" not in names
    assert not names["Meera"]["confirmed"] and names["Meera"]["source"] == "model"
    assert ct.world.context_for("Ask Meera") == []  # unconfirmed: unused
    ct.world.confirm(names["Meera"]["id"])
    assert ct.world.context_for("Ask Meera")


def test_world_offline_model_extracts_nothing(settings):
    ct = make(settings, Router(provider="offline"))
    ct.db.create_conversation("x")
    assert ct.world.extract(ct.router)["added"] == 0


def test_profile_sync_and_api(ct, api):
    api.put("/api/v1/profile", json={"projects": ["FinAura"], "goals": ["Launch FinAura beta"]})
    r = api.post("/api/v1/world/sync").json()
    assert r["synced_from_profile"] >= 2
    g = api.get("/api/v1/world").json()
    assert {e["name"] for e in g["entities"]} >= {"FinAura", "Launch FinAura beta"}
    assert any(rel["kind"] == "supports" for rel in g["relations"])


# ---- Workspaces ------------------------------------------------------------------------------
def test_workspace_scopes_new_work_and_prompt(ct, api, tmp_path):
    bad = api.post("/api/v1/workspaces", json={"name": "BizIQ", "folder": str(tmp_path)})
    assert bad.status_code == 400  # not an allowed folder: a workspace never grants file access
    w = api.post("/api/v1/workspaces", json={"name": "BizIQ", "context": "B2B analytics startup, Pune"}).json()
    assert api.put("/api/v1/workspaces/active", json={"workspace_id": w["id"]}).json()["workspace"]["active"]
    res = chat(api, "Remind me to email the investors tomorrow")
    assert "Active workspace: BizIQ. Context from the user: B2B analytics startup, Pune" in ct.router.calls[-1][0]
    assert res["assistant_message"]["meta"]["why"]["workspace"] == "BizIQ"
    convs = api.get(f"/api/v1/conversations?workspace_id={w['id']}").json()
    assert len(convs) == 1 and convs[0]["workspace_id"] == w["id"]
    tasks = api.get(f"/api/v1/tasks?workspace_id={w['id']}").json()
    assert tasks and all(t["workspace_id"] == w["id"] for t in tasks)
    m = api.post("/api/v1/missions", json={"objective": "Research competitor pricing in India",
                                           "require_checkpoint_approval": False}).json()
    assert m["workspace_id"] == w["id"]
    assert api.get(f"/api/v1/workspaces").json()[0]["counts"]["missions"] == 1
    api.delete(f"/api/v1/workspaces/{w['id']}")
    assert api.get("/api/v1/workspaces/active").json()["workspace"] is None


# ---- Skill Forge -----------------------------------------------------------------------------
def test_skill_from_completed_mission_reuses_plan(ct, api):
    m = ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False))
    assert m["status"] == "completed"
    r = api.post("/api/v1/skills", json={"mission_id": m["id"], "name": "Scholarship scan",
                                         "objective_template": "Research scholarships for a {country} masters"})
    assert r.status_code == 201, r.text
    sk = r.json()
    assert sk["parameters"] == ["country"]
    assert api.post(f"/api/v1/skills/{sk['id']}/run", json={"values": {}}).status_code == 400
    calls_before = sum(1 for s, _ in ct.router.calls if "You plan missions" in s)
    run = api.post(f"/api/v1/skills/{sk['id']}/run", json={"values": {"country": "Dutch"}}).json()
    assert run["objective"] == "Research scholarships for a Dutch masters"
    assert run["skill_id"] == sk["id"] and run["plan"]["planner"].startswith("skill:")
    assert sum(1 for s, _ in ct.router.calls if "You plan missions" in s) == calls_before  # no re-planning
    assert run["status"] == "awaiting_approval"  # the checkpoint is re-added for every run
    gate = next(s for s in run["steps"] if s["kind"] == "approval")
    ct.broker.approve(gate["approval_id"])
    assert ct.missions.get(run["id"])["status"] == "completed"
    sk = api.get("/api/v1/skills").json()[0]
    assert sk["runs"] == 1 and sk["successes"] == 1


def test_skill_requires_completed_mission(ct, api):
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))
    assert m["status"] == "awaiting_approval"
    r = api.post("/api/v1/skills", json={"mission_id": m["id"], "name": "Exam plan"})
    assert r.status_code == 400 and "completed" in r.json()["error"]["message"]


# ---- Simulation Lab --------------------------------------------------------------------------
def test_simulation_has_no_side_effects_then_starts_same_plan(ct, api, settings):
    before = (len(ct.missions.list()), len(ct.broker.list()), len(list(settings.missions_dir.iterdir())))
    sim = api.post("/api/v1/simulate", json={"objective": "Research hostels near MIT-WPU"}).json()
    assert (len(ct.missions.list()), len(ct.broker.list()), len(list(settings.missions_dir.iterdir()))) == before
    assert sim["approvals_needed"] == 1 and sim["estimated_model_calls"] >= 2
    assert any("template plan" in r for r in sim["risks"])  # fake planner returned no JSON
    assert sim["estimate"]["samples"] == 0  # no history yet: no invented estimate
    m = api.post("/api/v1/simulate/start", json={"objective": sim["objective"], "kind": sim["kind"],
                                                 "plan": sim["plan"]}).json()
    assert [s["title"] for s in m["steps"]] == [s["title"] for s in sim["plan"]["steps"]]
    assert m["plan"]["planner"].startswith("simulated:")


def test_simulation_flags_tool_decisions(ct):
    from backend.missions.models import MissionPlan, PlannedStep
    import backend.simulation.lab as lab

    plan = MissionPlan(title="Fetch", steps=[PlannedStep(title="Fetch the page", agent_id="research", kind="tool",
                                                          tool="browser.fetch", arguments={"url": "https://x.org"}),
                                             PlannedStep(title="Run tests", agent_id="research", kind="tool",
                                                         tool="terminal.execute", arguments={"command": "ls"})])
    orig = lab.make_plan
    lab.make_plan = lambda *a, **k: plan
    try:
        sim = ct.simulation.simulate(lab.SimulationIn(objective="Fetch https://x.org and test"))
    finally:
        lab.make_plan = orig
    d = {s["tool"]: s for s in sim["steps"] if s["tool"]}
    assert d["browser.fetch"]["decision"] == "queue"
    assert d["terminal.execute"]["decision"] == "denied"  # research agent is not scoped for commands
    assert any("would be blocked" in r for r in sim["risks"])


# ---- Dream Engine + Evolution ----------------------------------------------------------------
def test_dream_suggestions_are_grounded_and_not_repeated(ct, api):
    old = (date.today() - timedelta(days=5)).isoformat()
    ct.db.create_task("Submit DBMS assignment", due_date=old)
    ct.db.create_task("Fresh task", due_date=date.today().isoformat())
    api.put("/api/v1/profile", json={"goals": ["Publish a research paper on federated learning"]})
    ct.world.upsert(EntityIn(type="person", name="Kabir"), source="model", confirmed=False)
    for _ in range(2):
        ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False))
    assert api.post("/api/v1/dream/run").json()["added"] >= 4
    sugg = api.get("/api/v1/dream/suggestions").json()
    kinds = {s["kind"] for s in sugg}
    assert {"task", "goal", "skill", "cleanup"} <= kinds
    assert not any("Fresh task" in s["title"] for s in sugg)
    assert api.post("/api/v1/dream/run").json()["added"] == 0  # same week: nothing repeated
    goal = next(s for s in sugg if s["kind"] == "goal")
    r = api.post(f"/api/v1/dream/suggestions/{goal['id']}/decide", json={"accept": True}).json()
    m = ct.missions.get(r["result"]["mission"])
    assert m["status"] == "awaiting_approval"  # accepting still goes through the checkpoint
    task = next(s for s in sugg if s["kind"] == "task")
    assert api.post(f"/api/v1/dream/suggestions/{task['id']}/decide", json={"accept": False}).json()["status"] == "dismissed"
    assert api.post(f"/api/v1/dream/suggestions/{task['id']}/decide", json={"accept": True}).status_code == 400


def test_evolution_counts_real_records(ct, api):
    ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                 require_checkpoint_approval=False))
    ct.db.create_task("one")
    ev = api.get("/api/v1/evolution?weeks=4").json()
    assert len(ev["weeks"]) == 4
    this = ev["weeks"][-1]
    assert this["missions_completed"] == 1 and this["success_rate"] == 1.0 and this["tasks_created"] == 1
    assert ev["weeks"][0]["success_rate"] is None  # no data: no number
