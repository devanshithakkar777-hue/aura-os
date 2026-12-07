"""Embedding interface. v0.1 ships a dependency-free token-overlap scorer so retrieval works offline;
swap in Ollama embeddings (e.g. nomic-embed-text) or pgvector in v0.3 without changing callers."""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9][a-z0-9\-]+")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "you", "your", "are", "was", "were", "have", "has", "can",
    "what", "how", "why", "when", "where", "who", "help", "please", "about", "into", "from", "will", "would",
    "could", "should", "me", "my", "our", "its", "it's", "i'm", "a", "an", "to", "of", "in", "on", "is",
}


def tokenize(text: str) -> list[str]:
    return [t for t in _WORD.findall(text.lower()) if t not in STOPWORDS and len(t) > 2]


def similarity(a: str, b: str) -> float:
    ta, tb = set(tokenize(a)), set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
