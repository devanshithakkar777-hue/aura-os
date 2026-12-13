from __future__ import annotations

from pathlib import Path

from backend.tools.runtime import run_tool


def _ctx(container, mission_id=None):
    return container.tools.context("developer", mission_id=mission_id)


def _mission(container):
    from backend.missions.models import MissionIn
    plan = {"title": "Write notes", "steps": [{"title": "Write the notes", "agent_id": "developer",
                                               "kind": "draft"}]}
    return container.missions.create(MissionIn(objective="Write notes", require_checkpoint_approval=False),
                                     plan_override=plan)


def test_undo_mission_restores_bytes_and_removes_created(container, client):
    m = _mission(container)
    root = container.settings.documents_dir
    keep = root / "keep.txt"
    keep.write_bytes(b"original \x00 bytes")
    gone = root / "gone.txt"
    gone.write_text("delete me")
    ctx = _ctx(container, m["id"])
    assert run_tool("files.write", {"path": str(keep), "content": "v2", "overwrite": True}, ctx).ok
    assert run_tool("files.write", {"path": str(keep), "content": "v3", "overwrite": True}, ctx).ok
    assert run_tool("files.write", {"path": str(root / "new.md"), "content": "hi"}, ctx).ok
    assert run_tool("files.delete", {"path": str(gone)}, ctx).ok
    prev = client.get(f"/api/v1/missions/{m['id']}/undo/preview").json()
    assert len(prev["changes"]) == 4 and prev["conflicts"] == []
    r = client.post(f"/api/v1/missions/{m['id']}/undo").json()
    assert r["undone"] == 4 and not r["failed"]
    assert keep.read_bytes() == b"original \x00 bytes"  # byte-identical
    assert not (root / "new.md").exists()
    assert gone.read_text() == "delete me"
    assert client.post(f"/api/v1/missions/{m['id']}/undo").json()["undone"] == 0  # nothing left


def test_undo_refuses_when_you_edited_the_file_later(container):
    root = container.settings.documents_dir
    f = root / "draft.txt"
    ctx = _ctx(container)
    assert run_tool("files.write", {"path": str(f), "content": "aura wrote this"}, ctx).ok
    f.write_text("then I edited it")
    cid = container.timemachine.changes()[0]["id"]
    r = container.timemachine.undo_change(cid)
    assert not r["ok"] and "changed after" in r["error"]
    assert f.read_text() == "then I edited it"


def test_external_actions_listed_as_not_undoable(container):
    m = _mission(container)
    container.db._insert("tool_runs", {"id": "run_x", "tool": "email.send", "agent_id": "communication",
                                       "approval_id": None, "mission_id": m["id"], "arguments": {}, "ok": 1,
                                       "output": "sent", "error": "", "duration_ms": 1,
                                       "created_at": "2026-12-13T00:00:00"})
    p = container.timemachine.preview(m["id"])
    assert [x["tool"] for x in p["not_undoable"]] == ["email.send"]


def test_running_mission_cannot_be_undone(container, client):
    from backend.missions.models import MissionIn
    m = container.missions.create(MissionIn(objective="Plan my semester exams"))  # waits at checkpoint
    assert client.post(f"/api/v1/missions/{m['id']}/undo").status_code == 409
