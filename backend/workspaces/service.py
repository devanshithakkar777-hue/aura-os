"""Workspaces: separate contexts (e.g. BizIQ, FinAura, studies). While a workspace is active,
new conversations, tasks and missions belong to it, its context note is given to every agent,
and lists can be filtered to it. A workspace folder must be one of the folders you already
allowed in Settings, so a workspace never grants new file access."""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from backend.contracts import Out
from backend.memory.store import Database, new_id, now_iso

ACTIVE_KEY = "active_workspace"


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field("", max_length=300)
    context: str = Field("", max_length=2000)
    folder: str | None = None
    color: str = Field("#8b5cf6", pattern=r"^#[0-9a-fA-F]{6}$")


class WorkspaceOut(Out):
    id: str
    name: str
    description: str
    context: str
    folder: str | None = None
    color: str
    archived: bool
    created_at: str
    updated_at: str
    active: bool = False
    counts: dict[str, int] = Field(default_factory=dict)


class Workspaces:
    def __init__(self, db: Database, tools) -> None:
        self.db, self.tools = db, tools

    def _check_folder(self, folder: str | None) -> str | None:
        if not folder:
            return None
        resolved = str(Path(folder).expanduser().resolve())
        if resolved not in self.tools.folders():
            raise ValueError("add this folder in Settings > Folders AURA may use first")
        return resolved

    def active_id(self) -> str | None:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (ACTIVE_KEY,))
        wid = json.loads(row["value"]) if row else None
        if not wid:
            return None
        ok = self.db._one("SELECT id FROM workspaces WHERE id = ? AND archived = 0", (wid,))
        return wid if ok else None

    def active(self) -> dict | None:
        wid = self.active_id()
        return self.get(wid) if wid else None

    def set_active(self, workspace_id: str | None) -> dict | None:
        if workspace_id and not self.get(workspace_id):
            raise ValueError("workspace not found")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (ACTIVE_KEY, json.dumps(workspace_id), now_iso()))
        return self.active()

    def _out(self, r: dict) -> dict:
        r["archived"] = bool(r["archived"])
        r["active"] = r["id"] == self.active_id()
        q = lambda t: self.db._one(f"SELECT COUNT(*) AS n FROM {t} WHERE workspace_id = ?", (r["id"],))["n"]  # noqa: E731
        r["counts"] = {"missions": q("missions"), "tasks": q("tasks"), "conversations": q("conversations")}
        return r

    def list(self, include_archived: bool = False) -> list[dict]:
        rows = self.db._all("SELECT * FROM workspaces" + ("" if include_archived else " WHERE archived = 0") +
                            " ORDER BY name")
        return [self._out(r) for r in rows]

    def get(self, workspace_id: str) -> dict | None:
        r = self.db._one("SELECT * FROM workspaces WHERE id = ?", (workspace_id,))
        return self._out(r) if r else None

    def create(self, w: WorkspaceIn) -> dict:
        ts = now_iso()
        row = {"id": new_id("wsp"), "name": w.name, "description": w.description, "context": w.context,
               "folder": self._check_folder(w.folder), "color": w.color, "archived": 0, "created_at": ts,
               "updated_at": ts}
        self.db._insert("workspaces", row)
        return self.get(row["id"])  # type: ignore[return-value]

    def update(self, workspace_id: str, w: WorkspaceIn) -> dict:
        if not self.get(workspace_id):
            raise ValueError("workspace not found")
        self.db._update("workspaces", workspace_id, {"name": w.name, "description": w.description,
                                                     "context": w.context, "folder": self._check_folder(w.folder),
                                                     "color": w.color, "updated_at": now_iso()})
        return self.get(workspace_id)  # type: ignore[return-value]

    def archive(self, workspace_id: str) -> None:
        self.db._update("workspaces", workspace_id, {"archived": 1, "updated_at": now_iso()})
        if self.active_id() == workspace_id:
            self.set_active(None)

    def prompt_block(self) -> str:
        w = self.active()
        if not w:
            return ""
        return f"Active workspace: {w['name']}." + (f" Context from the user: {w['context']}" if w["context"] else "")
