from __future__ import annotations

from backend.memory.embeddings import Embedder
from backend.memory.retrieval import relevant_context
from backend.memory.store import Database

TOPICS = {"germany": [1.0, 0.0, 0.0], "masters": [0.9, 0.1, 0.0], "cooking": [0.0, 0.0, 1.0]}


class FakeEmbedder(Embedder):
    def __init__(self, db):
        super().__init__("http://127.0.0.1:9", "fake-embed", db)
        self.embedded: list[str] = []

    def available(self):
        return True

    def embed(self, texts):
        self.embedded += texts
        out = []
        for t in texts:
            v = [0.0, 0.0, 0.0]
            for word, vec in TOPICS.items():
                if word in t.lower() or (word == "germany" and "berlin" in t.lower()):
                    v = [a + b for a, b in zip(v, vec)]
            out.append(v if any(v) else [0.0, 1.0, 0.0])
        return out


def test_semantic_ranking_matches_without_shared_words(tmp_path):
    db = Database(tmp_path / "a.db")
    db.add_memory("agent:career", "Wants to study in Berlin after graduating")
    db.add_memory("agent:career", "Likes cooking pasta on weekends")
    emb = FakeEmbedder(db)
    ctx = relevant_context(db, "options for germany", None, "agent:career", embedder=emb)
    assert any("Berlin" in c for c in ctx)
    assert not any("pasta" in c for c in ctx)
    # vectors are cached: a second query only embeds the query itself
    emb.embedded.clear()
    relevant_context(db, "germany again", None, "agent:career", embedder=emb)
    assert emb.embedded == ["germany again"]


def test_keyword_fallback_when_no_model(tmp_path):
    db = Database(tmp_path / "a.db")
    db.add_memory("agent:career", "Applying for research internships in Germany")
    emb = Embedder("http://127.0.0.1:9", "nomic-embed-text", db)
    assert emb.status()["mode"] == "keyword"
    ctx = relevant_context(db, "research internships", None, "agent:career", embedder=emb)
    assert any("internships" in c for c in ctx)
