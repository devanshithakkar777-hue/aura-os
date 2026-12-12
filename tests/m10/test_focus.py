"""ADHD-friendly focus kit: one next action with a reason, tiny steps, focus sessions, chat."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from backend.focus.service import FocusService
from backend.models.base import ModelResponse


class StepRouter:
    def __init__(self, text):
        self.text, self.kwargs = text, []

    def chat(self, system, messages, **kw):
        self.kwargs.append(kw)
        return ModelResponse(text=self.text, provider="ollama", model="qwen3:8b")


def test_next_action_prefers_overdue_then_explains(container):
    db = container.db
    today = date.today()
    db.create_task("Tidy desk", priority="low")
    db.create_task("Submit thesis chapter", priority="medium", due_date=(today - timedelta(days=1)).isoformat())
    db.create_task("Plan BizIQ pitch", priority="high")
    f = FocusService(db)
    a = f.next_action()
    assert a["kind"] == "task" and a["title"] == "Submit thesis chapter"
    assert a["reason"] == "Because it was due yesterday." and a["first_step"]["minutes"] == 2
    b = f.next_action(skip=[a["id"]])  # "not now": the next one, still a single action
    assert b["title"] == "Plan BizIQ pitch" and "high priority" in b["reason"]


def test_nothing_to_do_is_said_plainly(container):
    a = FocusService(container.db).next_action()
    assert a["kind"] == "none" and "no open tasks" in a["reason"]


def test_breakdown_uses_local_model_and_clamps_minutes(container):
    t = container.db.create_task("Write cover letter")
    r = StepRouter('{"steps": [{"title": "Open the job post", "minutes": 1}, {"title": "List 3 matching skills", '
                   '"minutes": 40}, {"title": "Draft the opening line", "minutes": 10}]}')
    steps = FocusService(container.db, r).breakdown(t["id"])
    assert [s["minutes"] for s in steps] == [2, 15, 10] and steps[0]["source"] == "model"
    assert r.kwargs[0].get("sensitive") is True  # tasks never go to a cloud model for this


def test_breakdown_falls_back_to_template_and_steps_flow(container):
    t = container.db.create_task("Prepare viva")
    f = FocusService(container.db, StepRouter("sorry, no JSON"))
    steps = f.breakdown(t["id"])
    assert len(steps) == 4 and steps[0]["source"] == "template" and all(2 <= s["minutes"] <= 15 for s in steps)
    a = f.next_action()
    assert a["first_step"]["id"] == steps[0]["id"] and a["steps_left"] == 4
    out = f.complete_step(steps[0]["id"])
    assert out["next"]["id"] == steps[1]["id"] and out["message"].startswith("Done. Next,")
    for s in steps[1:]:
        out = f.complete_step(s["id"])
    assert out["all_done"] and "every step" in out["message"]


def test_focus_session_holds_notifications_and_checks_in(container):
    t = container.db.create_task("Read paper")
    f = container.focus
    s = f.start(25, t["id"])
    assert f.active() and s["remaining_seconds"] > 0 and container.db._one(
        "SELECT status FROM tasks WHERE id = ?", (t["id"],))["status"] == "in_progress"
    assert container.watch.focus_active()  # the background watch holds notifications
    out = f.end(s["id"], "smaller")
    assert "smaller" in out["message"] and len(out["steps"]) == 4  # no steps yet: it breaks the task down
    assert not f.active()
    s2 = f.start(10, t["id"])
    out2 = f.end(s2["id"], "smaller")  # steps exist: the next one is split in two
    assert out2["steps"][0]["title"].startswith("Just start") and out2["steps"][1]["title"].startswith("Finish:")
    assert out2["steps"][0]["minutes"] <= 5 and len(out2["steps"]) == 5


def test_api_and_chat(container, client):
    t = client.post("/api/v1/tasks", json={"title": "Email professor"}).json()
    now = client.get("/api/v1/focus/now").json()
    assert now["id"] == t["id"]
    custom = client.post(f"/api/v1/tasks/{t['id']}/breakdown",
                         json={"steps": [{"title": "Find the email", "minutes": 2}, {"title": "Write 3 lines", "minutes": 10}]}).json()
    assert [s["source"] for s in custom] == ["you", "you"]
    assert client.post(f"/api/v1/focus/steps/{custom[0]['id']}/done").json()["next"]["title"] == "Write 3 lines"
    s = client.post("/api/v1/focus/start", json={"minutes": 15, "task_id": t["id"]}).json()
    assert client.get("/api/v1/focus/current").json()["id"] == s["id"]
    assert client.post(f"/api/v1/focus/{s['id']}/end", json={"outcome": "nope"}).status_code == 400
    assert client.post(f"/api/v1/focus/{s['id']}/end", json={"outcome": "done"}).json()["outcome"] == "done"
    r = client.post("/api/v1/chat", json={"message": "what should I do right now?"}).json()
    msg = r["assistant_message"]
    assert msg["model"] == "domain:focus" and "Email professor" in msg["content"] and "Write 3 lines" in msg["content"]
