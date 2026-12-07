"""Long-term memory: durable facts and preferences, namespaced per agent or project.

v0.1 stores plain text in SQLite. v0.3 adds embeddings and semantic retrieval (pgvector or a
local vector store) behind this same interface.
"""
from __future__ import annotations

from backend.memory.store import Database

PROFILE_NAMESPACE = "user:profile"


def remember(db: Database, content: str, namespace: str = PROFILE_NAMESPACE, kind: str = "semantic") -> dict:
    return db.add_memory(namespace, content.strip(), kind)


def recall(db: Database, namespaces: list[str], limit: int = 8) -> list[str]:
    facts: list[str] = []
    for ns in namespaces:
        facts.extend(m["content"] for m in db.list_memories(ns))  # expired memories are excluded
    return facts[:limit]
