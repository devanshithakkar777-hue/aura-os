from datetime import datetime, timedelta, timezone

import pytest

from backend.approvals.broker import EXECUTION_NOTE, ApprovalError
from backend.approvals.policies import Permission, get_policy, requires_approval


def test_policy_table():
    assert get_policy("filesystem.search").permission is Permission.AUTOMATIC
    assert get_policy("email.create_draft").permission is Permission.AUTOMATIC
    assert requires_approval("email.send") and requires_approval("payments.purchase")
    assert get_policy("terminal.execute").permission is Permission.RESTRICTED
    assert get_policy("totally.new.tool").permission is Permission.RESTRICTED  # deny by default


def test_lifecycle_approve_records_but_does_not_execute(container):
    agent = container.registry.get("communication")
    rec = container.broker.propose(agent, "email.send", "Send internship email", {"to": "x@y.org"})
    done = container.broker.approve(rec["id"])
    # email has no connector: approving records the decision and executes nothing
    assert done["status"] == "approved" and done["execution_status"] == "not_executable"
    assert "nothing was sent" in done["decision_note"]
    assert EXECUTION_NOTE
    with pytest.raises(ApprovalError):
        container.broker.reject(rec["id"])


def test_edit_reject_cancel(container):
    agent = container.registry.get("developer")
    a = container.broker.propose(agent, "github.modify", "Push to main")
    edited = container.broker.edit(a["id"], summary="Push to feature branch", arguments={"branch": "feat"})
    assert edited["summary"] == "Push to feature branch" and edited["arguments"] == {"branch": "feat"}
    assert container.broker.reject(a["id"], "not now")["status"] == "rejected"
    b = container.broker.propose(agent, "terminal.execute", "rm -rf build")
    assert container.broker.cancel(b["id"])["status"] == "cancelled"


def test_expiry(container):
    agent = container.registry.get("finance")
    a = container.broker.propose(agent, "payments.purchase", "Buy course")
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
    container.db.update_approval(a["id"], {"expires_at": past})
    assert container.broker.list("pending") == []
    assert container.db.get_approval(a["id"])["status"] == "expired"


def test_approval_api(client, container):
    rec = container.broker.propose(container.registry.get("career"), "forms.submit", "Submit DAAD form")
    assert client.get("/api/v1/approvals?status=pending").json()[0]["id"] == rec["id"]
    assert client.post(f"/api/v1/approvals/{rec['id']}/reject", json={"reason": "later"}).json()["status"] == "rejected"
    assert client.post(f"/api/v1/approvals/{rec['id']}/approve").status_code == 409
    assert client.post("/api/v1/approvals/apr_missing/approve").status_code == 404
    assert len(client.get("/api/v1/approvals/policies").json()) >= 15
