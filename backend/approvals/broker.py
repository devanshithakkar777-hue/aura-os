"""Central approval broker. Every sensitive action passes through here.

v0.1 guarantee: the broker NEVER executes an action. Approving records your decision and
the audit trail; real execution arrives with connectors in a later release.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.agents.base import AgentProfile
import json

from backend.approvals.policies import ACTION_CLASSES, RELAXABLE, Permission, action_class, get_policy
from backend.memory.store import Database, new_id, now_iso

EXECUTION_NOTE = "Decision recorded."
RULES_KEY = "approval_rules"


class ApprovalError(ValueError):
    pass


@dataclass
class Evaluation:
    tool: str
    permission: Permission
    allowed_for_agent: bool
    decision: str  # auto | queue | denied | needs_connection
    reason: str


class ApprovalBroker:
    def __init__(self, db: Database, ttl_hours: int = 72) -> None:
        self.db = db
        self.ttl = timedelta(hours=ttl_hours)
        self.listeners: list = []  # called after every decision (desktop, voice, expiry)
        self.executor = None  # ToolService.execute_approved: runs approved local tools
        self.connected = lambda tool: False  # ConnectorService.tool_ready: account connections you made
        self.integration_off = lambda tool: None  # IntegrationRegistry.tool_disabled: integrations you turned off

    # ---- rules by action type (only the desktop UI can change these; agents cannot) ------
    def rules(self) -> dict[str, str]:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (RULES_KEY,))
        saved = json.loads(row["value"]) if row else {}
        return {c: saved.get(c, "ask") for c in ACTION_CLASSES}

    def set_rules(self, rules: dict[str, str], actor: str = "you") -> dict[str, str]:
        current = self.rules()
        for c, v in rules.items():
            if c not in ACTION_CLASSES or v not in ("ask", "auto", "block"):
                raise ValueError(f"unknown rule {c}={v}")
            if v == "auto" and c not in RELAXABLE:
                raise ValueError(f"{c} actions always need your approval")
            if c == "checkpoint" and v == "block":
                raise ValueError("mission checkpoints cannot be blocked; cancel the mission instead")
            current[c] = v
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (RULES_KEY, json.dumps(current), now_iso()))
        self.db.log_activity("approvals.rules", "Approval rules by action type updated", agent_id="security",
                             detail={"rules": current, "by": actor})
        return current

    def evaluate(self, agent: AgentProfile, tool: str) -> Evaluation:
        policy = get_policy(tool)
        scoped = tool in agent.allowed_tools
        if not scoped:
            return Evaluation(tool, policy.permission, False, "denied",
                              f"{agent.name} is not permitted to use {tool}")
        off = self.integration_off(tool)
        if off:
            return Evaluation(tool, policy.permission, True, "denied", f"you turned off the {off} integration")
        cls = action_class(tool)
        rule = self.rules()[cls]
        if rule == "block":
            return Evaluation(tool, policy.permission, True, "denied", f"you blocked {cls} actions")
        if (rule == "auto" and cls in RELAXABLE and policy.permission is Permission.APPROVAL
                and policy.risk != "high"):
            return Evaluation(tool, policy.permission, True, "auto", f"you allow {cls} actions without asking")
        if policy.permission is Permission.AUTOMATIC:
            return Evaluation(tool, policy.permission, True, "auto", "automatic and scoped")
        if policy.permission is Permission.CONNECTION:
            if self.connected(tool):
                return Evaluation(tool, policy.permission, True, "auto", "read-only, account connected by you")
            return Evaluation(tool, policy.permission, True, "needs_connection",
                              "requires an explicit account connection")
        return Evaluation(tool, policy.permission, True, "queue", "requires your approval")

    def propose(self, agent: AgentProfile, tool: str, summary: str, arguments: dict[str, Any] | None = None,
                conversation_id: str | None = None) -> dict[str, Any]:
        policy = get_policy(tool)
        created = datetime.now(timezone.utc)
        record = {
            "id": new_id("apr"),
            "agent_id": agent.id,
            "action_type": policy.label,
            "tool": tool,
            "summary": summary[:300],
            "arguments": arguments or {},
            "risk": policy.risk,
            "status": "pending",
            "conversation_id": conversation_id,
            "decision_note": "",
            "created_at": created.isoformat(timespec="seconds"),
            "expires_at": (created + self.ttl).isoformat(timespec="seconds"),
            "decided_at": None,
        }
        self.db.insert_approval(record)
        self.db.log_activity("approval.requested", f"{agent.name} requested: {policy.label}", agent_id=agent.id,
                             detail={"approval_id": record["id"], "tool": tool, "risk": policy.risk})
        return record

    def expire_stale(self) -> int:
        now = datetime.now(timezone.utc)
        count = 0
        for a in self.db.list_approvals("pending"):
            if datetime.fromisoformat(a["expires_at"]) < now:
                self.db.update_approval(a["id"], {"status": "expired", "decided_at": now_iso()})
                self.db.log_activity("approval.expired", f"Approval expired: {a['action_type']}",
                                     agent_id=a["agent_id"], detail={"approval_id": a["id"]})
                count += 1
        if count:
            self._notify()
        return count

    def _notify(self) -> None:
        for fn in self.listeners:
            try:
                fn()
            except Exception:  # noqa: BLE001 - a listener must never break a decision
                import logging
                logging.getLogger("aura.approvals").exception("approval listener failed")

    def list(self, status: str | None = None) -> list[dict[str, Any]]:
        self.expire_stale()
        return self.db.list_approvals(status)

    def _pending(self, approval_id: str) -> dict[str, Any]:
        self.expire_stale()
        a = self.db.get_approval(approval_id)
        if not a:
            raise ApprovalError("approval not found")
        if a["status"] != "pending":
            raise ApprovalError(f"approval is already {a['status']}")
        return a

    def _decide(self, approval_id: str, status: str, note: str, via: str) -> dict[str, Any]:
        a = self._pending(approval_id)
        self.db.update_approval(approval_id, {"status": status, "decision_note": note, "decided_at": now_iso()})
        if status == "approved" and self.executor is not None:
            # Runs only what you approved, with the arguments shown on the card.
            fields = self.executor(self.db.get_approval(approval_id))
            if fields:
                self.db.update_approval(approval_id, fields)
        self.db.log_activity(f"approval.{status}", f"You {status} {a['action_type']} ({via})",
                             agent_id=a["agent_id"], detail={"approval_id": approval_id, "via": via})
        self._notify()
        return self.db.get_approval(approval_id)  # type: ignore[return-value]

    def approve(self, approval_id: str, via: str = "desktop") -> dict[str, Any]:
        return self._decide(approval_id, "approved", EXECUTION_NOTE, via)

    def reject(self, approval_id: str, reason: str = "", via: str = "desktop") -> dict[str, Any]:
        return self._decide(approval_id, "rejected", reason or "Rejected by you.", via)

    def cancel(self, approval_id: str, via: str = "desktop") -> dict[str, Any]:
        return self._decide(approval_id, "cancelled", "Cancelled.", via)

    def edit(self, approval_id: str, summary: str | None = None,
             arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        a = self._pending(approval_id)
        fields: dict[str, Any] = {}
        if summary:
            fields["summary"] = summary[:300]
        if arguments is not None:
            fields["arguments"] = arguments
        if fields:
            self.db.update_approval(approval_id, fields)
            self.db.log_activity("approval.edited", f"You edited {a['action_type']}", agent_id=a["agent_id"],
                                 detail={"approval_id": approval_id})
        return self.db.get_approval(approval_id)  # type: ignore[return-value]

    def latest_pending_for(self, conversation_id: str) -> dict[str, Any] | None:
        for a in self.list("pending"):
            if a["conversation_id"] == conversation_id:
                return a
        return None
