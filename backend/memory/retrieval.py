"""Retrieve relevant context from stored memories and past conversations.

Profile facts are always included; agent memories and past messages are ranked by the embedder
(semantic when an Ollama embedding model is installed, keyword overlap otherwise)."""
from __future__ import annotations

from backend.memory.embeddings import Embedder, tokenize
from backend.memory.long_term import PROFILE_NAMESPACE
from backend.memory.store import Database


PAST_MESSAGE_KEYWORD_MIN = 0.2   # past chat snippets need a clear overlap, not one shared word
PAST_MESSAGE_SEMANTIC_MIN = 0.6


def relevant_context(db: Database, query: str, conversation_id: str | None, agent_namespace: str,
                     limit: int = 2, embedder: Embedder | None = None) -> list[str]:
    embedder = embedder or Embedder("http://127.0.0.1:9", "none")
    snippets = [f"Known fact: {m['content']}" for m in db.list_memories(PROFILE_NAMESPACE)[:6]]
    agent_mem = db.list_memories(agent_namespace)
    if agent_mem:
        by_id = {m["id"]: m for m in agent_mem}
        ranked = embedder.rank(query, [(m["id"], "memory", m["content"]) for m in agent_mem])
        snippets += [f"Known fact: {by_id[ref]['content']}" for _, ref in ranked[:4]]
    pool = db.search_messages(tokenize(query)[:8], limit=25, exclude_conversation=conversation_id)
    if embedder.available():  # semantic search can match without shared words: widen the pool
        pool += [m for m in db.recent_messages_all(60, exclude_conversation=conversation_id)
                 if m["id"] not in {p["id"] for p in pool}]
    pool = [m for m in pool if not (m["role"] == "assistant" and m.get("provider") in ("offline", "aura"))]
    by_id = {m["id"]: m for m in pool}
    floor = PAST_MESSAGE_SEMANTIC_MIN if embedder.available() else PAST_MESSAGE_KEYWORD_MIN
    ranked = [(sc, ref) for sc, ref in embedder.rank(query, [(m["id"], "message", m["content"]) for m in pool])
              if sc >= floor]
    for _, ref in ranked[:limit]:
        m = by_id[ref]
        snippets.append(f"Earlier ({m['role']}, {m['created_at'][:10]}): {m['content'][:400]}")
    return snippets
