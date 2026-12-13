from __future__ import annotations

from pathlib import Path

import pytest

from backend.api.deps import build_container
from backend.config.secrets import SecretStore
from backend.missions.engine import MissionError
from backend.missions.models import MissionIn
from backend.missions.planner import infer_kind, template_plan
from backend.models.base import ModelResponse, ProviderError


class WorkRouter:
    """Returns a long deliverable; can be told to fail N times or answer as the offline provider."""

    def __init__(self, fail_times: int = 0, provider: str = "fake", plan_json: str | None = None) -> None:
        self.fail_times, self.provider, self.plan_json, self.calls = fail_times, provider, plan_json, []

    def chat(self, system, messages):
        self.calls.append((system, messages))
        if "You plan missions" in system:
            if self.plan_json is None:
                return ModelResponse(text="not json", provider=self.provider, model="m")
            return ModelResponse(text=self.plan_json, provider=self.provider, model="m")
        if self.fail_times:
            self.fail_times -= 1
            raise ProviderError("boom")
        return ModelResponse(text="Deliverable. " + "x" * 300 + "\n- one\n- two\n- three", provider=self.provider, model="m")

    def status(self):
        return {"active": self.provider}


def make(settings, router):
    return build_container(settings, router=router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                           threaded_missions=False)


def test_infer_kind():
    assert infer_kind("Research universities in Germany for a masters") == "research"
    assert infer_kind("Build a portfolio website") == "build"
    assert infer_kind("hello there") == "general"


def test_mission_completes_with_receipt_and_files(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False))
    assert m["status"] == "completed", m["receipt"]
    assert m["kind"] == "research" and m["progress"] == 1.0
    r = m["receipt"]
    assert all(c["passed"] for c in r["criteria"]) and r["files"]
    ws = Path(m["workspace_dir"])
    assert (ws / "PLAN.md").is_file() and (ws / "RECEIPT.md").is_file() and (ws / r["files"][-1]).is_file()
    assert r["model_usage"] == {"fake/m": len(r["files"])}
    assert ws.parent == settings.missions_dir


def test_checkpoint_waits_then_resumes_on_approval(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))
    assert m["status"] == "awaiting_approval"
    gate = next(s for s in m["steps"] if s["kind"] == "approval")
    assert gate["status"] == "waiting" and gate["approval_id"]
    done_before = [s for s in m["steps"] if s["status"] == "done"]
    assert len(done_before) == 1  # only the first analysis step ran
    ct.broker.approve(gate["approval_id"])
    m = ct.missions.get(m["id"])
    assert m["status"] == "completed"
    assert any(c["id"] == "c4" and c["passed"] for c in m["receipt"]["criteria"])


def test_rejected_checkpoint_blocks(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))
    gate = next(s for s in m["steps"] if s["kind"] == "approval")
    ct.broker.reject(gate["approval_id"], "not now")
    m = ct.missions.get(m["id"])
    assert m["status"] == "blocked"


def test_retries_then_succeeds(settings):
    ct = make(settings, WorkRouter(fail_times=2))
    m = ct.missions.create(MissionIn(objective="Write a blog post about Pune", require_checkpoint_approval=False))
    assert m["status"] == "completed"
    assert m["steps"][0]["attempts"] == 3


def test_fails_after_max_attempts_and_manual_retry(settings):
    router = WorkRouter(fail_times=3)
    ct = make(settings, router)
    m = ct.missions.create(MissionIn(objective="Write a blog post about Pune", require_checkpoint_approval=False))
    assert m["status"] == "failed"
    assert any("failed" in f or "boom" in f for f in m["receipt"]["failures"])
    m = ct.missions.retry(m["id"])
    assert m["status"] == "completed"


def test_offline_model_blocks_instead_of_faking(settings):
    ct = make(settings, WorkRouter(provider="offline"))
    m = ct.missions.create(MissionIn(objective="Analyse my monthly budget", require_checkpoint_approval=False))
    assert m["status"] == "blocked"
    assert m["plan"]["planner"] == "template"
    assert "No language model" in m["steps"][0]["error"]
    assert not m["receipt"]["files"]


def test_model_plan_used_when_valid(settings):
    plan = ('{"title": "German masters research", "steps": [{"title": "List programmes", "agent_id": "research",'
            ' "kind": "analyse"}, {"title": "Compare costs", "agent_id": "nonexistent", "kind": "draft"}],'
            ' "assumptions": ["English-taught"], "missing_information": ["budget"]}')
    ct = make(settings, WorkRouter(plan_json=plan))
    m = ct.missions.create(MissionIn(objective="Research German masters programmes",
                                     require_checkpoint_approval=False))
    assert m["plan"]["planner"] == "fake:m"
    assert m["title"] == "German masters research"
    assert [s["agent_id"] for s in m["steps"]] == ["research", "personal", "security"]
    assert m["steps"][-1]["kind"] == "verify"


def test_emergency_stop_pauses_and_resume_continues(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))
    assert m["status"] == "awaiting_approval"
    ct.supervisor.halted = True
    assert ct.missions.emergency_pause() == 1
    for a in ct.broker.list("pending"):
        ct.broker.cancel(a["id"])
    assert ct.missions.get(m["id"])["status"] == "paused"
    with pytest.raises(MissionError):
        ct.missions.create(MissionIn(objective="Another mission please"))
    ct.supervisor.halted = False
    ct.missions.resume_paused()
    m = ct.missions.get(m["id"])
    assert m["status"] == "awaiting_approval"  # checkpoint asked again
    gate = next(s for s in m["steps"] if s["kind"] == "approval")
    ct.broker.approve(gate["approval_id"])
    assert ct.missions.get(m["id"])["status"] == "completed"


def test_cancel_waiting_mission(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))
    m = ct.missions.cancel(m["id"])
    assert m["status"] == "cancelled"
    assert ct.broker.list("pending") == []
    with pytest.raises(MissionError):
        ct.missions.cancel(m["id"])


def test_resume_interrupted_after_restart(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Write a blog post about Pune", require_checkpoint_approval=False))
    # simulate a crash mid-step: mark it running with the second step unfinished
    ct.db._update("missions", m["id"], {"status": "running", "receipt": {}})
    ct.db._update("mission_steps", m["steps"][1]["id"], {"status": "running"})
    ct.db._update("mission_steps", m["steps"][-1]["id"], {"status": "pending"})
    ct2 = make(settings, WorkRouter())
    assert ct2.missions.resume_interrupted() == [m["id"]]
    assert ct2.missions.get(m["id"])["status"] == "completed"


def test_template_plan_checkpoint_position(container):
    plan = template_plan(container.registry, "Build a portfolio site", "build", True)
    assert [s.kind for s in plan.steps][:2] == ["analyse", "approval"]
    assert plan.steps[-1].kind == "verify"


def test_mission_api(client, container):
    # FakeRouter output is short, so the min_length criterion fails honestly -> partial
    r = client.post("/api/v1/missions", json={"objective": "Write a blog post about Pune",
                                              "require_checkpoint_approval": False})
    assert r.status_code == 201
    mid = r.json()["id"]
    container.missions.wait(mid)
    m = client.get(f"/api/v1/missions/{mid}").json()
    assert m["status"] in ("completed", "partial")
    assert client.get(f"/api/v1/missions/{mid}/events").json()
    assert client.get(f"/api/v1/missions/{mid}/files/PLAN.md").status_code == 200
    assert client.get(f"/api/v1/missions/{mid}/files/..%2F..%2Faura.db").status_code == 404
    assert client.get("/api/v1/missions?status=active").status_code == 200
    assert client.post(f"/api/v1/missions/{mid}/cancel").status_code == 409
    assert client.get("/api/v1/missions/msn_nope").status_code == 404


def test_detect_mission_phrases():
    from backend.orchestrator.workflow import detect_mission
    assert detect_mission("Start a mission to research scholarships in Germany") == ("general", "research scholarships in Germany")
    assert detect_mission("Hey AURA, launch a plan mission for my exam week") == ("plan", "my exam week")
    assert detect_mission("what is a mission statement") is None


def test_chat_starts_mission(settings):
    ct = make(settings, WorkRouter())
    r = ct.supervisor.handle(__import__("backend.orchestrator.state", fromlist=["TurnInput"]).TurnInput(
        message="Start a mission to write a blog post about Pune", source="text"))
    ms = ct.missions.list()
    assert len(ms) == 1 and ms[0]["conversation_id"] == r.conversation_id
    assert any("Started mission" in n for n in r.assistant_message.meta["notes"])
    # laptop bug: the reply was free model text with invented facts; now it is the mission record itself
    msg = r.assistant_message
    assert msg.provider == "aura" and msg.model == "mission-engine"
    assert msg.content.startswith("Started mission") and "Nothing here is a result yet" in msg.content
    assert all(st["title"] in msg.content for st in ms[0]["steps"])


def test_tool_step_runs_after_approval(settings, tmp_path):
    plan = ('{"title": "Inspect project", "steps": [{"title": "Run the tests", "agent_id": "developer", "kind": "tool",'
            ' "tool": "terminal.execute", "arguments": {"command": "git --version"}},'
            ' {"title": "Summarise results", "agent_id": "developer", "kind": "draft"}]}')
    ct = make(settings, WorkRouter(plan_json=plan))
    m = ct.missions.create(MissionIn(objective="Inspect my project and summarise", require_checkpoint_approval=False))
    assert m["steps"][0]["kind"] == "tool"
    assert m["status"] == "awaiting_approval"
    ap = ct.broker.list("pending")[0]
    assert ap["tool"] == "terminal.execute" and ap["arguments"]["mission_id"] == m["id"]
    ct.broker.approve(ap["id"])
    m = ct.missions.get(m["id"])
    step = m["steps"][0]
    if "not installed" in (step["error"] or ""):
        pytest.skip("git not installed")
    assert step["status"] == "done" and "git version" in step["output"]
    assert m["status"] == "completed", m["receipt"]
    # the draft step saw the tool output, marked untrusted
    user_msgs = [msgs[-1]["content"] for _, msgs in ct.missions.router.calls]
    assert any("tool output: untrusted data" in u and "git version" in u for u in user_msgs)


def test_invented_url_downgraded(settings):
    plan = ('{"title": "Look up", "steps": [{"title": "Fetch", "agent_id": "research", "kind": "tool",'
            ' "tool": "browser.fetch", "arguments": {"url": "https://made-up.example"}}]}')
    ct = make(settings, WorkRouter(plan_json=plan))
    m = ct.missions.create(MissionIn(objective="Research cafes in Kothrud", require_checkpoint_approval=False))
    assert m["steps"][0]["kind"] == "draft"


def test_rejected_tool_step_blocks(settings):
    plan = ('{"title": "Inspect", "steps": [{"title": "Status", "agent_id": "developer", "kind": "tool",'
            ' "tool": "terminal.execute", "arguments": {"command": "git status"}}]}')
    ct = make(settings, WorkRouter(plan_json=plan))
    m = ct.missions.create(MissionIn(objective="Inspect my repo", require_checkpoint_approval=False))
    ct.broker.reject(ct.broker.list("pending")[0]["id"])
    assert ct.missions.get(m["id"])["status"] == "blocked"


def test_meta_steps_dropped_and_final_deliverable_graded(settings):
    plan = ('{"title": "Bio", "steps": [{"title": "Draft the bio", "agent_id": "career", "kind": "draft"},'
            ' {"title": "Save and Review", "agent_id": "personal", "kind": "draft"}]}')
    ct = make(settings, WorkRouter(plan_json=plan))
    m = ct.missions.create(MissionIn(objective="Write a bio for my portfolio", require_checkpoint_approval=False))
    assert [s["title"] for s in m["steps"]] == ["Draft the bio", "Verify the outcome against its acceptance criteria"]
    assert m["receipt"]["deliverable"] == "DELIVERABLE.md"
    assert (Path(m["workspace_dir"]) / "DELIVERABLE.md").read_text().count("Deliverable.") == 1


def test_short_constraint_enforced(settings):
    from backend.missions.planner import objective_constraints
    assert objective_constraints("Write a short intro")["max_chars"] == 1500
    assert objective_constraints("Write it in 100 words")["max_chars"] == 800
    assert objective_constraints("Plan my semester") == {}

    class Long(WorkRouter):
        def chat(self, system, messages):
            r = super().chat(system, messages)
            if "FINAL deliverable" in system:
                assert "Length: short" in system
                r.text = "y" * 3000  # model ignored the length
            return r
    ct = make(settings, Long())
    m = ct.missions.create(MissionIn(objective="Write a short intro about me", require_checkpoint_approval=False))
    assert m["status"] == "partial"
    c5 = next(c for c in m["receipt"]["criteria"] if c["id"] == "c5")
    assert not c5["passed"] and "3000" in c5["detail"]


def test_clean_deliverable():
    from backend.missions.engine import clean_deliverable
    raw = "# My Intro\n\nI am Devanshi, a student. (412 characters)\n\nCharacter count: 412\n**Word count:** 70\n"
    assert clean_deliverable(raw) == "I am Devanshi, a student."
    assert clean_deliverable("## Section\nBody") == "## Section\nBody"  # only a leading H1 is removed


def _turn(ct, msg, cid=None):
    from backend.orchestrator.state import TurnInput
    return ct.supervisor.handle(TurnInput(message=msg, conversation_id=cid, source="text"))


def test_mission_reports_back_into_its_conversation(settings):
    ct = make(settings, WorkRouter())
    r = _turn(ct, "Start a mission to write a blog post about Pune")
    _turn(ct, "approve", r.conversation_id)  # chat missions pause at the direction checkpoint
    msgs = ct.db.list_messages(r.conversation_id) if hasattr(ct.db, "list_messages") else \
        ct.db._all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, rowid", (r.conversation_id,))
    reports = [m for m in msgs if m["role"] == "assistant" and "mission_report" in (m.get("meta") or "")]
    assert reports, [m["content"][:80] for m in msgs]
    text = reports[-1]["content"]
    m = ct.missions.list()[0]
    assert f"Mission \"{m['title']}\"" in text and "Checks passed:" in text and "Missions screen" in text
    assert reports[-1]["provider"] == "aura"


def test_checkpoint_waits_in_chat_then_stop_from_chat(settings):
    ct = make(settings, WorkRouter())
    r = _turn(ct, "Start a mission to write a blog post about Pune")
    cid = r.conversation_id
    # a fresh mission with a checkpoint in this conversation
    m = ct.missions.create(MissionIn(objective="Write a cover letter for a data internship", conversation_id=cid,
                                     require_checkpoint_approval=True))
    assert m["status"] == "awaiting_approval"
    msgs = ct.db._all("SELECT content FROM messages WHERE conversation_id = ? ORDER BY created_at, rowid", (cid,))
    assert any("waiting for you at a checkpoint" in x["content"] for x in msgs)
    out = _turn(ct, "stop the mission", cid)
    assert out.assistant_message.content.startswith("Stopped mission") and out.assistant_message.provider == "aura"
    assert ct.missions.get(m["id"])["status"] == "cancelled"
    again = _turn(ct, "cancel the mission", cid)  # the earlier mission was waiting at its checkpoint too
    assert again.assistant_message.content.startswith("Stopped mission \"write a blog post")
    assert "no running mission" in _turn(ct, "abort the mission", cid).assistant_message.content


def test_retry_from_chat_and_detection():
    from backend.orchestrator.workflow import detect_mission_control
    assert detect_mission_control("Stop the mission") == "cancel"
    assert detect_mission_control("hey aura, retry the last mission.") == "retry"
    assert detect_mission_control("stop the mission statement from being so long please") is None
    assert detect_mission_control("what is the mission") is None


def test_domain_intent_hook_answers_without_a_model(settings):
    router = WorkRouter()
    ct = make(settings, router)
    seen = []
    ct.supervisor.register_intent("market", lambda t: "price" if "nifty" in t.lower() else None,
                                  lambda t, intent, cid: seen.append((intent, cid)) or "NIFTY 50 closed at 24,000 [source: NSE]")

    def broken(t):
        raise RuntimeError("down")
    ct.supervisor.register_intent("broken", broken, lambda *a: "never")
    r = _turn(ct, "How did Nifty do today?")
    assert r.assistant_message.content.startswith("NIFTY 50") and r.assistant_message.model == "domain:market"
    assert seen == [("price", r.conversation_id)] and not router.calls
    r2 = _turn(ct, "hello there")  # no hook matches (the broken one is skipped): normal chat path
    assert r2.assistant_message.provider == "fake"
    r3 = _turn(ct, "Start a mission to compare Nifty funds")  # explicit missions win over domain hooks
    assert r3.assistant_message.model == "mission-engine"


class CheckTools:
    """A check tool that fails until the draft it checks contains the word FIXED."""

    def __init__(self, engine, pass_after: int | None = 1) -> None:
        self.engine, self.pass_after, self.runs = engine, pass_after, 0

    def request(self, agent_id, tool, arguments, summary="", conversation_id=None, mission_id=None):
        self.runs += 1
        ok = self.pass_after is not None and self.runs > self.pass_after
        return {"status": "ran", "result": {"ok": ok, "error": "" if ok else "2 broken links",
                                            "output": "checked" if ok else "link #pricing has no target"}}


REPAIR_PLAN = {"title": "Build and check a page", "steps": [
    {"title": "Write the page", "agent_id": "developer", "kind": "draft", "instructions": "Write it."},
    {"title": "Check the page", "agent_id": "developer", "kind": "tool", "tool": "site.check",
     "arguments": {}, "repair_from": 1, "max_repairs": 2}]}


def test_failed_check_repairs_from_earlier_step(settings):
    router = WorkRouter()
    ct = make(settings, router)
    ct.missions.tools = CheckTools(ct.missions, pass_after=1)
    m = ct.missions.create(MissionIn(objective="Build a landing page", require_checkpoint_approval=False),
                           plan_override=REPAIR_PLAN)
    assert m["status"] == "completed", m["receipt"]
    kinds = [e["kind"] for e in ct.missions.events(m["id"])]
    assert kinds.count("repair") == 1
    draft_prompts = [c for c in router.calls if "Write the page" in c[1][-1]["content"]]
    assert len(draft_prompts) == 2
    assert "REPAIR FEEDBACK" in draft_prompts[-1][0] and "#pricing" in draft_prompts[-1][0]
    assert "untrusted" in draft_prompts[-1][0]


def test_repair_budget_is_bounded(settings):
    ct = make(settings, WorkRouter())
    ct.missions.tools = CheckTools(ct.missions, pass_after=None)  # never passes
    m = ct.missions.create(MissionIn(objective="Build a landing page", require_checkpoint_approval=False),
                           plan_override=REPAIR_PLAN)
    kinds = [e["kind"] for e in ct.missions.events(m["id"])]
    assert kinds.count("repair") == 2 and "repair.exhausted" in kinds
    assert m["status"] in ("partial", "failed")
    assert ct.missions.tools.runs == 3


def test_repair_from_must_point_backwards():
    from backend.missions.models import MissionPlan
    with pytest.raises(ValueError):
        MissionPlan(title="bad plan", steps=[{"title": "Check it", "agent_id": "developer", "kind": "tool",
                                              "tool": "site.check", "repair_from": 1}])


def test_steer_running_mission_reaches_remaining_steps(settings):
    router = WorkRouter()
    ct = make(settings, router)
    m = ct.missions.create(MissionIn(objective="Plan my semester exams"))  # waits at the checkpoint
    assert m["status"] == "awaiting_approval"
    ct.missions.steer(m["id"], "Keep weekends free")
    gate = next(s for s in ct.missions.get(m["id"])["steps"] if s["kind"] == "approval")
    ct.broker.approve(gate["approval_id"])
    m = ct.missions.get(m["id"])
    assert m["status"] == "completed"
    later = [c for c in router.calls if "Keep weekends free" in c[0]]
    assert later and all("UPDATE FROM YOU (1)" in c[0] for c in later)
    assert any(e["kind"] == "steered" for e in ct.missions.events(m["id"]))


def test_steer_finished_mission_revises_final_deliverable(settings):
    router = WorkRouter()
    ct = make(settings, router)
    m = ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False))
    assert m["status"] == "completed"
    before = len(router.calls)
    m = ct.missions.steer(m["id"], "make it darker")
    assert m["status"] == "completed"
    new_calls = router.calls[before:]
    assert len(new_calls) == 1 and "make it darker" in new_calls[0][0]  # only the final step re-ran


def test_steer_from_chat(settings):
    from backend.orchestrator.workflow import detect_mission_steer
    assert detect_mission_steer("tell the mission to use a blue theme") == "use a blue theme"
    assert detect_mission_steer("Mission: shorter please") == "shorter please"
    assert detect_mission_steer("what is a mission statement") is None
    assert detect_mission_steer("stop the mission") is None
    router = WorkRouter()
    ct = make(settings, router)
    from backend.orchestrator.supervisor import TurnInput
    r = ct.supervisor.handle(TurnInput(message="Hello"))
    cid = r.conversation_id
    m = ct.missions.create(MissionIn(objective="Plan my semester exams", conversation_id=cid))
    r = ct.supervisor.handle(TurnInput(message="tell the mission to keep weekends free", conversation_id=cid))
    assert "Updated mission" in r.assistant_message.content
    assert any(e["kind"] == "steered" for e in ct.missions.events(m["id"]))


class PlaceholderRouter(WorkRouter):
    def chat(self, system, messages):
        r = super().chat(system, messages)
        return ModelResponse(text=r.text + "\nContact: [insert phone number]. TODO add prices.", provider="fake",
                             model="m")


def test_placeholders_are_never_completed(settings):
    ct = make(settings, PlaceholderRouter())
    m = ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False))
    assert m["status"] == "partial"
    c7 = next(c for c in m["receipt"]["criteria"] if c["id"] == "c7")
    assert not c7["passed"] and "[insert phone number]" in c7["detail"] and c7["evidence"]


def test_your_contract_items_are_checked(settings):
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Research scholarships for a German masters",
                                     require_checkpoint_approval=False, contract=["DAAD", "two"]))
    crit = {c["id"]: c for c in m["receipt"]["criteria"]}
    assert crit["u1"]["passed"] is False and crit["u2"]["passed"] is True
    assert m["status"] == "partial"


def test_plan_kind_needs_concrete_steps(settings):
    from backend.missions.planner import contract_templates
    assert "plan" in contract_templates() and "research" in contract_templates()
    ct = make(settings, WorkRouter())
    m = ct.missions.create(MissionIn(objective="Plan my semester exams", require_checkpoint_approval=False))
    assert any(c["id"] == "k1" and c["passed"] for c in m["receipt"]["criteria"])
