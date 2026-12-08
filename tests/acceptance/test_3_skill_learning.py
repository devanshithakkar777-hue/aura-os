"""Acceptance test 3: observe permitted actions, build a structured workflow, ask about
ambiguity, test it, save a reusable skill, run it, and edit it into a new version."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore


def test_learn_skill_from_demonstration(settings, fake_router):
    ct = build_container(settings, router=fake_router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                         threaded_missions=False)
    with TestClient(create_app(ct)) as c:
        api = "/api/v1"
        # an action BEFORE recording is not captured
        c.post(f"{api}/tools/files.list/request", json={"agent_id": "personal", "arguments": {"path": "."}})
        rec = c.post(f"{api}/skill-recordings", json={"name": "Daily standup note"}).json()
        assert c.post(f"{api}/skill-recordings", json={"name": "second"}).status_code == 400  # one at a time

        # demonstration: write a note (needs approval), then read it back (automatic)
        r = c.post(f"{api}/tools/files.write/request", json={"agent_id": "developer", "arguments":
                   {"path": "standups/2026-12-08.md", "content": "Yesterday: M8. Today: M9."}}).json()
        assert r["status"] == "queued"
        assert c.post(f"{api}/approvals/{r['approval']['id']}/approve").status_code == 200
        r = c.post(f"{api}/tools/files.read/request", json={"agent_id": "developer",
                   "arguments": {"path": "standups/2026-12-08.md"}}).json()
        assert r["status"] == "ran" and "Today: M9." in r["result"]["output"]
        # a failed action is not learned
        c.post(f"{api}/tools/files.read/request", json={"agent_id": "personal", "arguments": {"path": "nope.md"}})

        d = c.post(f"{api}/skill-recordings/{rec['id']}/stop").json()
        assert [s["tool"] for s in d["steps"]] == ["files.write", "files.read"]
        qs = {q["id"]: q for q in d["questions"]}
        assert qs["s1.path"]["value"] == "2026-12-08.md" and qs["s1.path"]["kind"] == "date"
        assert "s1.content" in qs and "s2.path" in qs  # it asks instead of guessing

        answers = [{"question_id": "s1.path", "choice": "param", "param": "day"},
                   {"question_id": "s1.content", "choice": "param", "param": "notes"},
                   {"question_id": "s2.path", "choice": "param", "param": "day"}]
        assert c.post(f"{api}/skill-recordings/{rec['id']}/save",
                      json={"name": "Daily standup note", "answers": answers[:1]}).status_code == 400  # unanswered
        t = c.post(f"{api}/skill-recordings/{rec['id']}/test", json={"answers": answers}).json()
        assert "ok" in t, t
        assert t["ok"] and set(t["parameters"]) == {"day", "notes"}
        assert t["steps"][0]["decision"] == "queue" and t["steps"][1]["decision"] == "auto"
        assert not ct.broker.list("pending")  # testing created no approvals

        sk = c.post(f"{api}/skill-recordings/{rec['id']}/save",
                    json={"name": "Daily standup note", "answers": answers}).json()
        assert sk["parameters"] == ["day", "notes"] and sk["version"] == 1
        assert "{day}" in sk["plan"]["steps"][0]["arguments"]["path"]

        # run the learned skill: same approvals apply
        m = c.post(f"{api}/skills/{sk['id']}/run", json={"values": {"day": "2026-12-09.md", "notes": "Today: tests."},
                                                          "require_checkpoint_approval": False}).json()
        assert m["status"] == "awaiting_approval"
        ap = ct.broker.list("pending")[0]
        assert ap["tool"] == "files.write" and ap["arguments"]["path"].replace("\\", "/").endswith("standups/2026-12-09.md")
        c.post(f"{api}/approvals/{ap['id']}/approve")
        m = c.get(f"{api}/missions/{m['id']}").json()
        assert m["status"] == "completed", m["receipt"]
        assert (settings.documents_dir / "standups" / "2026-12-09.md").read_text() == "Today: tests."
        assert "Today: tests." in m["steps"][1]["output"]

        # editing saves a new version and keeps the old
        v2 = c.put(f"{api}/skills/{sk['id']}", json={"name": "Daily standup note", "description": "v2",
                                                      "objective_template": "Standup for {day}: {notes}"}).json()
        assert v2["version"] == 2 and v2["parent_id"] == sk["id"]
        assert {s["id"] for s in c.get(f"{api}/skills").json()} >= {sk["id"], v2["id"]}


def test_empty_recording_explains(settings, fake_router):
    ct = build_container(settings, router=fake_router, secrets=SecretStore(settings.profile_id, use_keyring=False))
    rec = ct.recorder.start(__import__("backend.skills.recorder", fromlist=["RecordingIn"]).RecordingIn(name="Nothing"))
    d = ct.recorder.stop(rec["id"])
    assert not d["steps"] and d["problems"]
