"""Embeddings for semantic memory.

When Ollama has an embedding model installed (default nomic-embed-text, ~270 MB, pulled only by
you: `ollama pull nomic-embed-text`), memories and past messages are ranked by cosine similarity
of their vectors, cached in the memory_vectors table. Otherwise AURA falls back to a
dependency-free token-overlap scorer, so retrieval always works offline.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time

import httpx

log = logging.getLogger("aura.memory")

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


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class Embedder:
    """Semantic scorer with an automatic keyword fallback."""

    SEMANTIC_THRESHOLD = 0.45  # cosine floor for "relevant" with nomic-embed-text
    KEYWORD_THRESHOLD = 0.08

    def __init__(self, host: str, model: str, db=None, timeout: float = 20.0) -> None:
        self.host, self.model, self.db, self.timeout = host.rstrip("/"), model, db, timeout
        self._cache: tuple[float, bool] = (0.0, False)

    def available(self) -> bool:
        ts, ok = self._cache
        if time.monotonic() - ts > 60:
            try:
                r = httpx.get(f"{self.host}/api/tags", timeout=2.0)
                names = [m.get("name", "") for m in r.json().get("models", [])]
                ok = any(n.split(":")[0] == self.model.split(":")[0] for n in names)
            except Exception:  # noqa: BLE001
                ok = False
            self._cache = (time.monotonic(), ok)
        return ok

    def status(self) -> dict:
        ok = self.available()
        return {"mode": "semantic" if ok else "keyword", "model": self.model, "installed": ok}

    def embed(self, texts: list[str]) -> list[list[float]]:
        r = httpx.post(f"{self.host}/api/embed", json={"model": self.model, "input": texts}, timeout=self.timeout)
        r.raise_for_status()
        vecs = r.json().get("embeddings") or []
        if len(vecs) != len(texts):
            raise ValueError("embedding count mismatch")
        return vecs

    def _vectors(self, items: list[tuple[str, str, str]]) -> dict[str, list[float]]:
        """items: (ref_id, ref_type, text). Uses and fills the SQLite vector cache."""
        out: dict[str, list[float]] = {}
        missing = []
        if self.db is not None:
            out = self.db.get_vectors([i[0] for i in items], self.model)
        missing = [i for i in items if i[0] not in out]
        for start in range(0, len(missing), 32):
            batch = missing[start:start + 32]
            vecs = self.embed([t[:2000] for _, _, t in batch])
            for (ref_id, ref_type, _), v in zip(batch, vecs):
                out[ref_id] = v
                if self.db is not None:
                    self.db.put_vector(ref_id, ref_type, self.model, v)
        return out

    def rank(self, query: str, items: list[tuple[str, str, str]]) -> list[tuple[float, str]]:
        """Return (score, ref_id) sorted by relevance, keeping only items above the threshold."""
        if not items:
            return []
        if self.available():
            try:
                qv = self.embed([query])[0]
                vecs = self._vectors(items)
                scored = [(cosine(qv, vecs[i[0]]), i[0]) for i in items if i[0] in vecs]
                return sorted([s for s in scored if s[0] >= self.SEMANTIC_THRESHOLD], reverse=True)
            except Exception as exc:  # noqa: BLE001 - fall back silently but log it
                log.warning("semantic ranking failed, using keywords: %s", exc)
                self._cache = (time.monotonic(), False)
        scored = [(similarity(query, t), ref) for ref, _, t in items]
        return sorted([s for s in scored if s[0] >= self.KEYWORD_THRESHOLD], reverse=True)


def vector_to_json(v: list[float]) -> str:
    return json.dumps([round(x, 6) for x in v])
