"""SQLite persistence for conversations, messages, tasks, approvals, activity and memories.

One file (data/database/aura.db). A fresh connection per operation keeps it safe to use from
FastAPI's thread pool; WAL mode lets the desktop UI read while the backend writes.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    agent_id TEXT,
    provider TEXT,
    model TEXT,
    meta TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'todo',
    priority TEXT NOT NULL DEFAULT 'medium',
    agent_id TEXT,
    conversation_id TEXT,
    due_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    tool TEXT NOT NULL,
    summary TEXT NOT NULL,
    arguments TEXT NOT NULL DEFAULT '{}',
    risk TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    conversation_id TEXT,
    decision_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approvals(status, created_at);
CREATE TABLE IF NOT EXISTS activity (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    agent_id TEXT,
    summary TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_time ON activity(created_at);
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    namespace TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'semantic',
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_ns ON memories(namespace);
"""

JSON_FIELDS = {"meta", "arguments", "detail"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for k in JSON_FIELDS & out.keys():
        try:
            out[k] = json.loads(out[k] or "{}")
        except json.JSONDecodeError:
            out[k] = {}
    return out


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---- generic helpers -------------------------------------------------
    def _insert(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        stored = {k: (json.dumps(v) if k in JSON_FIELDS else v) for k, v in data.items()}
        cols = ", ".join(stored)
        marks = ", ".join("?" for _ in stored)
        with self.connect() as conn:
            conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(stored.values()))
        return data

    def _update(self, table: str, row_id: str, data: dict[str, Any]) -> None:
        stored = {k: (json.dumps(v) if k in JSON_FIELDS else v) for k, v in data.items()}
        sets = ", ".join(f"{k} = ?" for k in stored)
        with self.connect() as conn:
            conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*stored.values(), row_id])

    def _one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        with self.connect() as conn:
            return _row(conn.execute(sql, params).fetchone())

    def _all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            return [_row(r) for r in conn.execute(sql, params).fetchall()]  # type: ignore[misc]

    # ---- conversations ---------------------------------------------------
    def create_conversation(self, title: str) -> dict[str, Any]:
        ts = now_iso()
        return self._insert("conversations", {"id": new_id("conv"), "title": title[:120] or "New conversation",
                                              "created_at": ts, "updated_at": ts})

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM conversations WHERE id = ?", (conv_id,))

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._all(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            "FROM conversations c ORDER BY updated_at DESC LIMIT ?", (limit,))

    def rename_conversation(self, conv_id: str, title: str) -> None:
        self._update("conversations", conv_id, {"title": title[:120], "updated_at": now_iso()})

    def delete_conversation(self, conv_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))

    # ---- messages --------------------------------------------------------
    def add_message(self, conversation_id: str, role: str, content: str, *, agent_id: str | None = None,
                    provider: str | None = None, model: str | None = None,
                    meta: dict[str, Any] | None = None) -> dict[str, Any]:
        msg = {"id": new_id("msg"), "conversation_id": conversation_id, "role": role, "content": content,
               "agent_id": agent_id, "provider": provider, "model": model, "meta": meta or {},
               "created_at": now_iso()}
        self._insert("messages", msg)
        self._update("conversations", conversation_id, {"updated_at": msg["created_at"]})
        return msg

    def list_messages(self, conversation_id: str, limit: int = 500) -> list[dict[str, Any]]:
        return self._all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, rowid LIMIT ?",
                         (conversation_id, limit))

    def recent_messages(self, conversation_id: str, limit: int) -> list[dict[str, Any]]:
        rows = self._all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at DESC, rowid DESC "
                         "LIMIT ?", (conversation_id, limit))
        return list(reversed(rows))

    def search_messages(self, terms: list[str], limit: int = 10,
                        exclude_conversation: str | None = None) -> list[dict[str, Any]]:
        if not terms:
            return []
        clause = " OR ".join("LOWER(content) LIKE ?" for _ in terms)
        params: list[Any] = [f"%{t.lower()}%" for t in terms]
        sql = f"SELECT * FROM messages WHERE ({clause})"
        if exclude_conversation:
            sql += " AND conversation_id != ?"
            params.append(exclude_conversation)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        return self._all(sql, tuple(params))

    # ---- tasks -----------------------------------------------------------
    def create_task(self, title: str, *, notes: str = "", priority: str = "medium", agent_id: str | None = None,
                    conversation_id: str | None = None, due_date: str | None = None,
                    status: str = "todo") -> dict[str, Any]:
        ts = now_iso()
        return self._insert("tasks", {"id": new_id("task"), "title": title[:200], "notes": notes, "status": status,
                                      "priority": priority, "agent_id": agent_id,
                                      "conversation_id": conversation_id, "due_date": due_date,
                                      "created_at": ts, "updated_at": ts})

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM tasks WHERE id = ?", (task_id,))

    def list_tasks(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return self._all("SELECT * FROM tasks WHERE status = ? ORDER BY created_at DESC", (status,))
        return self._all("SELECT * FROM tasks ORDER BY CASE status WHEN 'done' THEN 1 ELSE 0 END, created_at DESC")

    def update_task(self, task_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {k: v for k, v in fields.items() if k in {"title", "notes", "status", "priority", "due_date",
                                                              "agent_id"} and v is not None}
        if allowed:
            allowed["updated_at"] = now_iso()
            self._update("tasks", task_id, allowed)
        return self.get_task(task_id)

    def delete_task(self, task_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    # ---- approvals -------------------------------------------------------
    def insert_approval(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._insert("approvals", data)

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM approvals WHERE id = ?", (approval_id,))

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return self._all("SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC", (status,))
        return self._all("SELECT * FROM approvals ORDER BY created_at DESC")

    def update_approval(self, approval_id: str, fields: dict[str, Any]) -> None:
        self._update("approvals", approval_id, fields)

    # ---- activity --------------------------------------------------------
    def log_activity(self, kind: str, summary: str, *, agent_id: str | None = None,
                     detail: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._insert("activity", {"id": new_id("act"), "kind": kind, "agent_id": agent_id,
                                         "summary": summary[:300], "detail": detail or {}, "created_at": now_iso()})

    def list_activity(self, limit: int = 200, agent_id: str | None = None) -> list[dict[str, Any]]:
        if agent_id:
            return self._all("SELECT * FROM activity WHERE agent_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                             (agent_id, limit))
        return self._all("SELECT * FROM activity ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))

    # ---- memories --------------------------------------------------------
    def add_memory(self, namespace: str, content: str, kind: str = "semantic") -> dict[str, Any]:
        return self._insert("memories", {"id": new_id("mem"), "namespace": namespace, "kind": kind,
                                         "content": content, "created_at": now_iso()})

    def list_memories(self, namespace: str | None = None) -> list[dict[str, Any]]:
        if namespace:
            return self._all("SELECT * FROM memories WHERE namespace = ? ORDER BY created_at DESC", (namespace,))
        return self._all("SELECT * FROM memories ORDER BY created_at DESC")

    def stats(self) -> dict[str, int]:
        with self.connect() as conn:
            q = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
            return {
                "conversations": q("SELECT COUNT(*) FROM conversations"),
                "messages": q("SELECT COUNT(*) FROM messages"),
                "open_tasks": q("SELECT COUNT(*) FROM tasks WHERE status != 'done'"),
                "pending_approvals": q("SELECT COUNT(*) FROM approvals WHERE status = 'pending'"),
            }
