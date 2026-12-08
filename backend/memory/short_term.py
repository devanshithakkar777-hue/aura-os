"""Short-term (working) memory: the recent turns of the current conversation."""
from __future__ import annotations

from backend.memory.store import Database

DEFAULT_WINDOW = 12


def conversation_window(db: Database, conversation_id: str, window: int = DEFAULT_WINDOW) -> list[dict[str, str]]:
    """Return recent turns as chat messages ({role, content}) for the model."""
    out: list[dict[str, str]] = []
    rows = db.recent_messages(conversation_id, window)
    for i, m in enumerate(rows):
        if m["role"] not in ("user", "assistant"):
            continue
        if m["role"] == "assistant" and m.get("provider") in ("offline", "aura"):
            continue  # "no model connected" notices and approval receipts only confuse the model
        content = m["content"] if i == len(rows) - 1 else m["content"][:2500]
        if out and out[-1]["role"] == m["role"]:  # keep strict user/assistant alternation (Claude requires it)
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": m["role"], "content": content})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out
