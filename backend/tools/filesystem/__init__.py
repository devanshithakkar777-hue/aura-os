"""Scoped local file search. Only reads inside the configured documents folder."""
from __future__ import annotations

from pathlib import Path

TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".py", ".ts", ".tsx", ".js", ".html", ".tex", ".rst"}


def search_documents(root: Path, query: str, limit: int = 10) -> list[dict]:
    root = root.resolve()
    q = query.lower().strip()
    if not q or not root.is_dir():
        return []
    hits: list[dict] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        resolved = path.resolve()
        if root not in resolved.parents:  # symlink escape guard
            continue
        rel = str(resolved.relative_to(root))
        snippet = ""
        if q in path.name.lower():
            snippet = "(filename match)"
        elif path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size < 2_000_000:
            text = path.read_text(encoding="utf-8", errors="ignore")
            i = text.lower().find(q)
            if i >= 0:
                snippet = text[max(0, i - 80): i + 160].replace("\n", " ")
        if snippet:
            hits.append({"path": rel, "snippet": snippet})
            if len(hits) >= limit:
                break
    return hits
