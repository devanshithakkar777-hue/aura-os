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

from backend.memory import driver
from backend.memory.migrations import current_version, migrate


JSON_FIELDS = {"meta", "arguments", "detail", "plan", "receipt", "result", "parameters", "action", "data"}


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
    def __init__(self, path: Path | str, key: str | None = None) -> None:
        self.path = str(path)
        self.key = key  # SQLCipher key when database encryption is on (from Credential Manager)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.applied_migrations = migrate(self.path, key=key)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = driver.connect(self.path, self.key, timeout=10)
        conn.row_factory = driver.row_factory(self.key)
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
    def create_conversation(self, title: str, workspace_id: str | None = None) -> dict[str, Any]:
        ts = now_iso()
        return self._insert("conversations", {"id": new_id("conv"), "title": title[:120] or "New conversation",
                                              "created_at": ts, "updated_at": ts, "workspace_id": workspace_id})

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM conversations WHERE id = ?", (conv_id,))

    def list_conversations(self, limit: int = 50, workspace_id: str | None = None,
                           archived: bool = False) -> list[dict[str, Any]]:
        where, params = "WHERE c.archived = ? ", [1 if archived else 0]
        if workspace_id:
            where += "AND c.workspace_id = ? "
            params.append(workspace_id)
        return self._all(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            f"FROM conversations c {where}ORDER BY c.pinned DESC, updated_at DESC LIMIT ?", (*params, limit))

    def set_conversation_flags(self, conv_id: str, **flags: Any) -> None:
        ok = {k: int(bool(v)) for k, v in flags.items() if k in ("pinned", "archived") and v is not None}
        if ok:
            self._update("conversations", conv_id, ok)

    def delete_messages_from(self, conv_id: str, message_id: str) -> int:
        """Remove a message and everything after it in its conversation (edit / regenerate)."""
        with self.connect() as conn:
            row = conn.execute("SELECT rowid FROM messages WHERE id = ? AND conversation_id = ?",
                               (message_id, conv_id)).fetchone()
            if not row:
                return 0
            return conn.execute("DELETE FROM messages WHERE conversation_id = ? AND rowid >= ?",
                                (conv_id, row[0])).rowcount

    def branch_conversation(self, conv_id: str, upto_message_id: str) -> dict[str, Any] | None:
        """A new conversation with the messages up to and including one message; the original stays as is."""
        src = self.get_conversation(conv_id)
        msgs = self.list_messages(conv_id, limit=5000)
        idx = next((i for i, m in enumerate(msgs) if m["id"] == upto_message_id), None)
        if not src or idx is None:
            return None
        new = self.create_conversation(f"{src['title'][:100]} (branch)", src.get("workspace_id"))
        self._update("conversations", new["id"], {"branched_from": conv_id})
        for m in msgs[: idx + 1]:
            self._insert("messages", {**m, "id": new_id("msg"), "conversation_id": new["id"]})
        return self.get_conversation(new["id"])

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

    def recent_messages_all(self, limit: int, exclude_conversation: str | None = None) -> list[dict[str, Any]]:
        if exclude_conversation:
            return self._all("SELECT * FROM messages WHERE conversation_id != ? ORDER BY created_at DESC LIMIT ?",
                             (exclude_conversation, limit))
        return self._all("SELECT * FROM messages ORDER BY created_at DESC LIMIT ?", (limit,))

    # ---- semantic vectors -------------------------------------------------
    def get_vectors(self, ref_ids: list[str], model: str) -> dict[str, list[float]]:
        if not ref_ids:
            return {}
        marks = ",".join("?" for _ in ref_ids)
        with self.connect() as conn:
            rows = conn.execute(f"SELECT ref_id, vector FROM memory_vectors WHERE model = ? AND ref_id IN ({marks})",
                                [model, *ref_ids]).fetchall()
        return {r["ref_id"]: json.loads(r["vector"]) for r in rows}

    def put_vector(self, ref_id: str, ref_type: str, model: str, vector: list[float]) -> None:
        with self.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO memory_vectors (ref_id, ref_type, model, vector, created_at) "
                         "VALUES (?, ?, ?, ?, ?)", (ref_id, ref_type, model,
                                                    json.dumps([round(x, 6) for x in vector]), now_iso()))

    # ---- tasks -----------------------------------------------------------
    def create_task(self, title: str, *, notes: str = "", priority: str = "medium", agent_id: str | None = None,
                    conversation_id: str | None = None, due_date: str | None = None,
                    status: str = "todo", workspace_id: str | None = None) -> dict[str, Any]:
        ts = now_iso()
        return self._insert("tasks", {"id": new_id("task"), "title": title[:200], "notes": notes, "status": status,
                                      "priority": priority, "agent_id": agent_id,
                                      "conversation_id": conversation_id, "due_date": due_date,
                                      "created_at": ts, "updated_at": ts, "workspace_id": workspace_id})

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM tasks WHERE id = ?", (task_id,))

    def list_tasks(self, status: str | None = None, workspace_id: str | None = None) -> list[dict[str, Any]]:
        conds, params = [], []
        if status:
            conds.append("status = ?"); params.append(status)  # noqa: E702
        if workspace_id:
            conds.append("workspace_id = ?"); params.append(workspace_id)  # noqa: E702
        where = (" WHERE " + " AND ".join(conds)) if conds else ""
        return self._all(f"SELECT * FROM tasks{where} ORDER BY CASE status WHEN 'done' THEN 1 ELSE 0 END, "
                         "created_at DESC", tuple(params))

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
        from backend.observability import current_request_id

        return self._insert("activity", {"id": new_id("act"), "kind": kind, "agent_id": agent_id,
                                         "summary": summary[:300], "detail": detail or {}, "created_at": now_iso(),
                                         "request_id": current_request_id()})

    def schema_version(self) -> int:
        with self.connect() as conn:
            return current_version(conn)

    def list_activity(self, limit: int = 200, agent_id: str | None = None) -> list[dict[str, Any]]:
        if agent_id:
            return self._all("SELECT * FROM activity WHERE agent_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
                             (agent_id, limit))
        return self._all("SELECT * FROM activity ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))

    # ---- memories --------------------------------------------------------
    def add_memory(self, namespace: str, content: str, kind: str = "semantic", source: str = "user",
                   expires_at: str | None = None) -> dict[str, Any]:
        ts = now_iso()
        return self._insert("memories", {"id": new_id("mem"), "namespace": namespace, "kind": kind,
                                         "content": content, "created_at": ts, "updated_at": ts,
                                         "source": source, "expires_at": expires_at})

    def get_memory(self, memory_id: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM memories WHERE id = ?", (memory_id,))

    def list_memories(self, namespace: str | None = None, query: str | None = None,
                      include_expired: bool = False) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM memories WHERE 1=1", []
        if namespace:
            sql += " AND namespace = ?"
            params.append(namespace)
        if query:
            sql += " AND LOWER(content) LIKE ?"
            params.append(f"%{query.lower()}%")
        if not include_expired:
            sql += " AND (expires_at IS NULL OR expires_at > ?)"
            params.append(now_iso())
        return self._all(sql + " ORDER BY created_at DESC", tuple(params))

    def update_memory(self, memory_id: str, content: str | None = None, expires_at: str | None = None,
                      namespace: str | None = None) -> dict[str, Any] | None:
        fields: dict[str, Any] = {"updated_at": now_iso()}
        if content is not None:
            fields["content"] = content
        if expires_at is not None:
            fields["expires_at"] = expires_at or None
        if namespace:
            fields["namespace"] = namespace
        self._update("memories", memory_id, fields)
        return self.get_memory(memory_id)

    def delete_memory(self, memory_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    def stats(self) -> dict[str, int]:
        with self.connect() as conn:
            q = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
            return {
                "conversations": q("SELECT COUNT(*) FROM conversations"),
                "messages": q("SELECT COUNT(*) FROM messages"),
                "open_tasks": q("SELECT COUNT(*) FROM tasks WHERE status != 'done'"),
                "pending_approvals": q("SELECT COUNT(*) FROM approvals WHERE status = 'pending'"),
            }
