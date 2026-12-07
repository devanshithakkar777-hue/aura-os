"""Short-term (working) memory: the recent turns of the current conversation."""
from __future__ import annotations

from backend.memory.store import Database

DEFAULT_WINDOW = 12


def conversation_window(db: Database, conversation_id: str, window: int = DEFAULT_WINDOW) -> list[dict[str, str]]:
    """Return recent turns as chat messages ({role, content}) for the model."""
    out = []
    for m in db.recent_messages(conversation_id, window):
        if m["role"] in ("user", "assistant"):
            out.append({"role": m["role"], "content": m["content"]})
    return out
