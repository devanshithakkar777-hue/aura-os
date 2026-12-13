"""Time Machine: undo what AURA changed on disk.

Every file a tool writes or deletes is recorded here first: a snapshot of the old bytes (or the
trash copy for a delete) and a hash of the file before and after. Undo puts the old bytes back,
removes files AURA created (into the Time Machine store, never a permanent delete) and restores
deleted files. Undo refuses a file that changed since AURA touched it (you edited it later), so
it never overwrites your own work. External actions (email sent, GitHub comments, commands run)
cannot be undone; undo lists them so you know."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any

from backend.memory.store import Database, new_id, now_iso

# Tools whose effects leave the computer or cannot be reversed from a snapshot.
NOT_UNDOABLE = {
    "email.send": "The email was sent. Send a correction if needed.",
    "github.modify": "The GitHub change was made. Edit or reopen it on GitHub.",
    "calendar.create_event": "The calendar file was opened in your calendar app. Delete the event there.",
    "terminal.execute": "The command ran. Its effects outside tracked files are not snapshotted.",
    "desktop.open": "The app or link was opened.",
    "forms.submit": "The form was submitted.",
    "payments.purchase": "The purchase was made.",
}
READ_ONLY = {"files.read", "files.list", "filesystem.search", "browser.fetch", "browser.render", "memory.search",
             "audit.read", "email.read", "github.read", "site.check", "research.discover", "research.audit"}


def file_hash(p: Path) -> str | None:
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class TimeMachine:
    def __init__(self, db: Database, store_dir: Path) -> None:
        self.db, self.store = db, store_dir

    # ---- recording (called by tools) --------------------------------------------------
    def before_write(self, path: Path, tool: str, mission_id: str | None, approval_id: str | None) -> str:
        """Call before writing `path`. Returns the change id; call after_write when done."""
        cid = new_id("tmc")
        existed = path.is_file()
        snap = None
        if existed:
            d = self.store / cid
            d.mkdir(parents=True, exist_ok=True)
            snap = str(d / path.name)
            shutil.copy2(path, snap)
        self.db._insert("tm_changes", {"id": cid, "mission_id": mission_id, "approval_id": approval_id,
                                       "tool": tool, "action": "modified" if existed else "created",
                                       "path": str(path), "snapshot": snap, "hash_before": file_hash(path),
                                       "hash_after": None, "undone_at": None, "undo_note": "",
                                       "created_at": now_iso()})
        return cid

    def after_write(self, cid: str, path: Path) -> None:
        self.db._update("tm_changes", cid, {"hash_after": file_hash(path)})

    def deleted(self, path: Path, trash_copy: str, tool: str, mission_id: str | None,
                approval_id: str | None) -> str:
        cid = new_id("tmc")
        t = Path(trash_copy)
        self.db._insert("tm_changes", {"id": cid, "mission_id": mission_id, "approval_id": approval_id,
                                       "tool": tool, "action": "deleted", "path": str(path), "snapshot": trash_copy,
                                       "hash_before": file_hash(t) if t.is_file() else None, "hash_after": None,
                                       "undone_at": None, "undo_note": "", "created_at": now_iso()})
        return cid

    # ---- reading ----------------------------------------------------------------------
    def changes(self, mission_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if mission_id:
            return self.db._all("SELECT * FROM tm_changes WHERE mission_id = ? ORDER BY created_at, rowid",
                                (mission_id,))
        return self.db._all("SELECT * FROM tm_changes ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))

    def not_undoable(self, mission_id: str) -> list[dict[str, Any]]:
        runs = self.db._all("SELECT tool, created_at, output FROM tool_runs WHERE mission_id = ? AND ok = 1 "
                            "ORDER BY created_at", (mission_id,))
        return [{"tool": r["tool"], "at": r["created_at"], "note": NOT_UNDOABLE[r["tool"]]}
                for r in runs if r["tool"] in NOT_UNDOABLE]

    def preview(self, mission_id: str) -> dict[str, Any]:
        ch = [c for c in self.changes(mission_id) if not c["undone_at"]]
        return {"mission_id": mission_id, "changes": ch, "not_undoable": self.not_undoable(mission_id),
                "conflicts": [c["id"] for c in ch if not self._later(c) and self._conflict(c)]}

    def _later(self, c: dict[str, Any]) -> dict[str, Any] | None:
        return self.db._one("SELECT * FROM tm_changes WHERE path = ? AND undone_at IS NULL AND id != ? AND "
                            "(created_at > ? OR (created_at = ? AND rowid > (SELECT rowid FROM tm_changes "
                            "WHERE id = ?))) LIMIT 1", (c["path"], c["id"], c["created_at"], c["created_at"], c["id"]))

    # ---- undo -------------------------------------------------------------------------
    def _conflict(self, c: dict[str, Any]) -> str:
        if self._later(c):
            return "AURA changed this file again later: undo that change first"
        p = Path(c["path"])
        if c["action"] in ("created", "modified"):
            if p.exists() and file_hash(p) != c["hash_after"]:
                return "the file changed after AURA wrote it, so undo would overwrite newer work"
        elif c["action"] == "deleted" and p.exists():
            return "a file with that name exists again"
        return ""

    def undo_change(self, cid: str, actor: str = "you") -> dict[str, Any]:
        c = self.db._one("SELECT * FROM tm_changes WHERE id = ?", (cid,))
        if not c:
            return {"id": cid, "ok": False, "error": "no such change"}
        if c["undone_at"]:
            return {"id": cid, "ok": True, "note": "already undone"}
        why = self._conflict(c)
        if why:
            return {"id": cid, "ok": False, "path": c["path"], "error": why}
        p = Path(c["path"])
        if c["action"] == "created":
            if p.exists():  # keep a copy in the store instead of deleting outright
                d = self.store / cid / "removed"
                d.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), d / p.name)
            note = "removed the file AURA created (copy kept in the Time Machine store)"
        else:
            snap = Path(c["snapshot"] or "")
            if not snap.exists():
                return {"id": cid, "ok": False, "path": c["path"], "error": "the snapshot is missing"}
            p.parent.mkdir(parents=True, exist_ok=True)
            if snap.is_dir():
                shutil.copytree(snap, p)
            else:
                shutil.copy2(snap, p)
            if c["hash_before"] and file_hash(p) != c["hash_before"]:
                return {"id": cid, "ok": False, "path": c["path"], "error": "restored bytes do not match"}
            note = "restored the earlier version" if c["action"] == "modified" else "restored the deleted file"
        self.db._update("tm_changes", cid, {"undone_at": now_iso(), "undo_note": note})
        self.db.log_activity("timemachine.undo", f"Undo: {note} ({p.name})", agent_id="security",
                             detail={"change": cid, "path": str(p), "by": actor})
        return {"id": cid, "ok": True, "path": c["path"], "note": note}

    def undo_mission(self, mission_id: str, actor: str = "you") -> dict[str, Any]:
        """Undo newest first, so a file written twice ends at its original bytes."""
        todo = [c for c in self.changes(mission_id) if not c["undone_at"]]
        results = [self.undo_change(c["id"], actor) for c in reversed(todo)]
        return {"mission_id": mission_id, "undone": sum(1 for r in results if r["ok"]),
                "failed": [r for r in results if not r["ok"]], "results": results,
                "not_undoable": self.not_undoable(mission_id)}
