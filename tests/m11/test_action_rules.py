from __future__ import annotations

from backend.approvals.policies import action_class


def test_classes():
    assert action_class("email.send") == "send"
    assert action_class("github.modify") == "publish"
    assert action_class("payments.purchase") == "purchase"
    assert action_class("files.delete") == "delete"
    assert action_class("terminal.execute") == "privileged"
    assert action_class("files.write") == "write"
    assert action_class("browser.fetch") == "read"
    assert action_class("made.up") == "privileged"


def test_default_is_unchanged_ask(container):
    ag = container.registry.get("developer")
    assert container.broker.evaluate(ag, "files.write").decision == "queue"
    assert set(container.broker.rules().values()) == {"ask"}


def test_rules_auto_block_and_locks(container, client):
    r = client.put("/api/v1/approvals/rules", json={"rules": {"write": "auto"}})
    assert r.status_code == 200
    ag = container.registry.get("developer")
    assert container.broker.evaluate(ag, "files.write").decision == "auto"
    # high-risk tools never auto, even in a relaxed class; privileged stays queued
    assert container.broker.evaluate(ag, "terminal.execute").decision == "queue"
    for c in ("send", "publish", "purchase", "delete", "privileged", "checkpoint"):
        assert client.put("/api/v1/approvals/rules", json={"rules": {c: "auto"}}).status_code == 400
    assert client.put("/api/v1/approvals/rules", json={"rules": {"checkpoint": "block"}}).status_code == 400
    assert client.put("/api/v1/approvals/rules", json={"rules": {"send": "block"}}).status_code == 200
    comm = container.registry.get("communication")
    assert container.broker.evaluate(comm, "email.send").decision == "denied"
    rows = {x["action_class"]: x for x in client.get("/api/v1/approvals/rules").json()}
    assert rows["send"]["rule"] == "block" and rows["send"]["options"] == ["ask", "block"]
    assert "files.write" in rows["write"]["tools"]


def test_write_auto_runs_through_tool_service_and_is_undoable(container, client):
    client.put("/api/v1/approvals/rules", json={"rules": {"write": "auto"}})
    f = container.settings.documents_dir / "auto.txt"
    out = container.tools.request("developer", "files.write", {"path": str(f), "content": "x"})
    assert out["status"] == "ran" and f.read_text() == "x"
    assert container.timemachine.changes()[0]["path"] == str(f)


def test_approval_out_has_class(container, client):
    ag = container.registry.get("developer")
    container.broker.propose(ag, "files.write", "write a file", {"path": "a"})
    a = client.get("/api/v1/approvals").json()[0]
    assert a["action_class"] == "write"
