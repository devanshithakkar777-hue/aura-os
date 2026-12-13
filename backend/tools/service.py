"""Tool service: the one path from an agent's request to a tool run.

request() asks the approval broker first. Automatic tools run at once; approval tools are queued
and run only when you approve (the broker calls execute_approved). Email and GitHub run only
through accounts you connected yourself; forms and payments have no executor, so approving them
records the decision only."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.memory.store import now_iso
from backend.tools.runtime import ToolContext, executable, run_tool

FOLDERS_KEY = "tool_folders"


class ToolService:
    def __init__(self, db, settings, broker, registry, supervisor) -> None:
        self.db, self.settings, self.broker, self.registry, self.supervisor = db, settings, broker, registry, supervisor
        broker.executor = self.execute_approved
        self.connectors = None  # ConnectorService (Milestone 6), set by the container
        self.timemachine = None  # TimeMachine, set by the container

    # ---- folders you allow (only the desktop UI can change these; agents cannot) ---------
    def folders(self) -> list[str]:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (FOLDERS_KEY,))
        return json.loads(row["value"]) if row else []

    def set_folders(self, folders: list[str]) -> list[str]:
        clean = []
        for f in folders:
            p = Path(f).expanduser()
            if not p.is_absolute() or not p.is_dir():
                raise ValueError(f"not an existing absolute folder: {f}")
            if p.resolve() == Path(p.anchor).resolve() or p.resolve() == Path.home().resolve():
                raise ValueError("a whole drive or your entire home folder cannot be added; pick a project folder")
            clean.append(str(p.resolve()))
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (FOLDERS_KEY, json.dumps(clean), now_iso()))
        self.db.log_activity("tools.folders", f"Allowed folders updated ({len(clean)})", agent_id="security",
                             detail={"folders": clean})
        return clean

    def roots(self, mission_id: str | None = None) -> list[Path]:
        roots: list[Path] = []
        if mission_id:
            m = self.db._one("SELECT workspace_dir FROM missions WHERE id = ?", (mission_id,))
            if m:
                roots.append(Path(m["workspace_dir"]))
        self.settings.documents_dir.mkdir(parents=True, exist_ok=True)
        roots.append(self.settings.documents_dir)
        roots += [Path(f) for f in self.folders()]
        return roots

    def context(self, agent_id: str, mission_id: str | None = None, approval_id: str | None = None) -> ToolContext:
        return ToolContext(db=self.db, roots=self.roots(mission_id), trash_dir=self.settings.profile_dir / "trash",
                           agent_id=agent_id, mission_id=mission_id, approval_id=approval_id,
                           allow_private_network=getattr(self.settings, "allow_private_network", False),
                           halted=lambda: self.supervisor.halted,
                           secrets=self.connectors.secrets if self.connectors else None,
                           connections=self.connectors.connections() if self.connectors else {},
                           timemachine=self.timemachine)

    def _not_connected(self, tool: str) -> bool:
        return bool(self.connectors) and self.connectors.tool_ready(tool) is False

    # ---- requests -----------------------------------------------------------------------
    def request(self, agent_id: str, tool: str, arguments: dict[str, Any], summary: str = "",
                conversation_id: str | None = None, mission_id: str | None = None) -> dict[str, Any]:
        agent = self.registry.get(agent_id)
        if self.supervisor.halted:
            return {"status": "blocked", "reason": "emergency stop is active"}
        ev = self.broker.evaluate(agent, tool)
        if ev.decision == "denied":
            self.db.log_activity("action.blocked", f"Blocked {tool}: {ev.reason}", agent_id="security")
            return {"status": "denied", "reason": ev.reason}
        if ev.decision == "needs_connection" or self._not_connected(tool):
            return {"status": "needs_connection",
                    "reason": ev.reason if ev.decision == "needs_connection" else
                    "connect this account in Settings > Connections first"}
        if ev.decision == "auto":
            res = run_tool(tool, arguments, self.context(agent.id, mission_id))
            return {"status": "ran", "result": res.as_dict()}
        args = {**arguments, **({"mission_id": mission_id} if mission_id else {})}
        rec = self.broker.propose(agent, tool, summary or self._summary(tool, arguments), args,
                                  conversation_id=conversation_id)
        return {"status": "queued", "approval": rec}

    @staticmethod
    def _summary(tool: str, a: dict[str, Any]) -> str:
        key = a.get("command") or a.get("url") or a.get("path") or a.get("target") or ""
        return f"{tool}: {str(key)[:200]}"

    def execute_approved(self, approval: dict[str, Any]) -> dict[str, Any]:
        """Called by the broker after you approve. Returns fields to store on the approval."""
        tool = approval["tool"]
        if tool == "mission.checkpoint":
            return {"decision_note": "Approved. The mission continues."}
        if not executable(tool):
            return {"execution_status": "not_executable",
                    "decision_note": "Decision recorded. AURA has no connector for this action, so nothing was "
                                     "sent or changed."}
        if (approval["arguments"] or {}).get("record_only"):
            return {"execution_status": "not_executable",
                    "decision_note": "Decision recorded. This came from chat, so nothing was sent. Use Integrations "
                                     "> 'Ask AURA to send or create' to review and send the exact content."}
        if self._not_connected(tool):
            return {"execution_status": "not_executable",
                    "decision_note": "Decision recorded. This account is not connected (Settings > Connections), "
                                     "so nothing was sent or changed."}
        args = dict(approval["arguments"] or {})
        mission_id = args.pop("mission_id", None)
        args.pop("mission_step", None)
        res = run_tool(tool, args, self.context(approval["agent_id"], mission_id, approval["id"]))
        return {"execution_status": "succeeded" if res.ok else "failed", "result": res.as_dict(),
                "executed_at": now_iso(),
                "decision_note": "Approved and executed." if res.ok else f"Approved, but it failed: {res.error}"}
