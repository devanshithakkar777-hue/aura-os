"""Retrieve relevant context from past conversations and stored memories."""
from __future__ import annotations

from backend.memory.embeddings import similarity, tokenize
from backend.memory.long_term import PROFILE_NAMESPACE, recall
from backend.memory.store import Database


def relevant_context(db: Database, query: str, conversation_id: str | None, agent_namespace: str,
                     limit: int = 4) -> list[str]:
    snippets: list[str] = [f"Known fact: {f}" for f in recall(db, [PROFILE_NAMESPACE, agent_namespace], limit=6)]
    terms = tokenize(query)[:8]
    candidates = db.search_messages(terms, limit=25, exclude_conversation=conversation_id)
    ranked = sorted(candidates, key=lambda m: similarity(query, m["content"]), reverse=True)
    for m in ranked[:limit]:
        if similarity(query, m["content"]) < 0.08:
            break
        snippets.append(f"Earlier ({m['role']}, {m['created_at'][:10]}): {m['content'][:400]}")
    return snippets
