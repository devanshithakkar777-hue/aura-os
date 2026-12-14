"""Integration Gateway registry: every outside integration in one list, with an on/off switch.

Turning an integration off stops its tools at the approval broker (denied, not queued), even
for missions already running. Revoking also removes its stored key (connectors.disconnect).
Health is what AURA can check locally: connected or not, and the last result of its tools."""
from __future__ import annotations

import json
from typing import Any

from backend.memory.store import Database, now_iso

INTEGRATIONS: dict[str, dict[str, Any]] = {
    "github": {"label": "GitHub", "tools": ["github.read", "github.modify"], "connector": "github"},
    "email": {"label": "Email (SMTP/IMAP)", "tools": ["email.read", "email.send"], "connector": "email"},
    "calendar": {"label": "Calendar (.ics files)", "tools": ["calendar.create_event"], "connector": None},
    "web": {"label": "Web page reading", "tools": ["browser.fetch", "browser.render"], "connector": None},
    "scholarly": {"label": "Scholarly search (Crossref, OpenAlex, Semantic Scholar, arXiv)",
                  "tools": ["research.discover"], "connector": None},
    "cloud_models": {"label": "Cloud models (Claude, Gemini, Groq, OpenRouter, gateway)", "tools": [],
                     "connector": None},
}
KEY = "integrations_disabled"


class IntegrationRegistry:
    def __init__(self, db: Database, connectors: Any = None) -> None:
        self.db, self.connectors = db, connectors

    def disabled(self) -> set[str]:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (KEY,))
        return set(json.loads(row["value"])) if row else set()

    def tool_disabled(self, tool: str) -> str | None:
        """The integration that blocks this tool, or None."""
        off = self.disabled()
        return next((i for i in off if tool in INTEGRATIONS.get(i, {}).get("tools", [])), None)

    def set_enabled(self, iid: str, enabled: bool, actor: str = "you") -> dict[str, Any]:
        if iid not in INTEGRATIONS:
            raise ValueError("unknown integration")
        off = self.disabled()
        off.discard(iid) if enabled else off.add(iid)
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (KEY, json.dumps(sorted(off)), now_iso()))
        self.db.log_activity("integration.toggle", f"{INTEGRATIONS[iid]['label']} turned {'on' if enabled else 'off'}",
                             agent_id="security", detail={"integration": iid, "by": actor})
        return self.get(iid)

    def revoke(self, iid: str) -> dict[str, Any]:
        """Turn off and remove the stored key (if it has one)."""
        self.set_enabled(iid, False)
        conn = INTEGRATIONS[iid]["connector"]
        if conn and self.connectors is not None:
            self.connectors.disconnect(conn)
        return self.get(iid)

    def get(self, iid: str) -> dict[str, Any]:
        spec = INTEGRATIONS[iid]
        tools = spec["tools"]
        last = None
        if tools:
            q = ",".join("?" * len(tools))
            last = self.db._one(f"SELECT tool, ok, error, created_at FROM tool_runs WHERE tool IN ({q}) "
                                "ORDER BY created_at DESC, rowid DESC LIMIT 1", tuple(tools))
        connected = None
        if spec["connector"] and self.connectors is not None:
            connected = self.connectors.connected(spec["connector"])
        enabled = iid not in self.disabled()
        health = ("off" if not enabled else "not connected" if connected is False else
                  "unknown" if last is None else "ok" if last["ok"] else "last run failed")
        return {"id": iid, "label": spec["label"], "tools": tools, "enabled": enabled, "connected": connected,
                "health": health, "last_run": last}

    def list(self) -> list[dict[str, Any]]:
        return [self.get(i) for i in INTEGRATIONS]
