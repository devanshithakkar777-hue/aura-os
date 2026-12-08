"""A small, fixed scholarly world served in each provider's documented response shape. The sandbox cannot
reach the real APIs, so these fixtures stand in; the live run is scripts/eval_research.py on the laptop."""
from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass, field


@dataclass
class Paper:
    doi: str
    title: str
    authors: list[str]
    year: int
    venue: str = "Journal of Financial AI"
    abstract: str = ""
    dbs: set[str] = field(default_factory=lambda: {"crossref", "openalex"})
    retracted: bool = False
    s2_authors: list[str] | None = None  # what Semantic Scholar says, when it disagrees
    arxiv_id: str = ""


WORLD = [
    Paper("10.1000/xmarl.2022.1", "Explainable multi-agent reinforcement learning for personalised financial advisory",
          ["Asha Rao", "Ben Lee"], 2022, abstract="We propose an explainable multi-agent reinforcement learning "
          "framework for personalised financial advisory, using Shapley values to explain each agent's portfolio "
          "recommendation to clients.", dbs={"crossref", "openalex", "semanticscholar"}),
    Paper("10.1000/robo.2021.7", "Interpretable robo-advisors with reinforcement learning for personalised portfolios",
          ["Chen Wu"], 2021, abstract="An interpretable reinforcement learning robo-advisor that adapts portfolios "
          "to client risk profiles, with explanations of each rebalancing decision."),
    Paper("10.1000/retr.2023.2", "Trustworthy explainable multi-agent financial advisory at scale",
          ["Eve Shah"], 2023, abstract="Explainable multi-agent advisory system for retail investors.",
          retracted=True),
    Paper("", "Shapley explanations for cooperative multi-agent reinforcement learning in financial advisory",
          ["Farah Khan", "Gopal Das"], 2024, venue="arXiv preprint", abstract="Cooperative MARL agents for "
          "financial advisory explained with Shapley values.", dbs={"arxiv", "semanticscholar"}, arxiv_id="2401.00001"),
    Paper("", "Counterfactual explanations for multi-agent personalised financial advisory agents",
          ["Hana Ito"], 2025, venue="arXiv preprint", abstract="Counterfactual explanations for advisory agents.",
          dbs={"arxiv"}, arxiv_id="2502.00002"),
    # similar title, different paper (different year and authors): must never be merged with the first
    Paper("10.1000/xmarl.2023.9", "Explainable multi-agent reinforcement learning for personalised financial planning",
          ["Ivan Petrov"], 2023, abstract="Explainable MARL for personalised financial planning of households."),
    # Semantic Scholar lists the wrong first author: the registry disagrees -> partially verified
    Paper("10.1000/conf.2022.3", "Explainable reinforcement learning agents for financial advisory dialogue",
          ["Dana Iyer", "Kiran Bose"], 2022, abstract="Explainable reinforcement learning advisory dialogue agents.",
          dbs={"semanticscholar"}, s2_authors=["Wrong Person"]),
]
REGISTRY = {p.doi: p for p in WORLD if p.doi}  # every DOI resolves in the registries


def _cr_item(p: Paper) -> dict:
    it = {"DOI": p.doi, "title": [p.title], "issued": {"date-parts": [[p.year]]}, "container-title": [p.venue],
          "URL": f"https://doi.org/{p.doi}", "type": "journal-article", "is-referenced-by-count": 12,
          "author": [{"given": " ".join(a.split()[:-1]), "family": a.split()[-1]} for a in p.authors]}
    if p.abstract:
        it["abstract"] = f"<jats:p>{p.abstract}</jats:p>"
    if p.retracted:
        it["update-to"] = [{"type": "retraction", "DOI": p.doi}]
    return it


def _oa_work(p: Paper) -> dict:
    words = p.abstract.split()
    inv: dict[str, list[int]] = {}
    for i, w in enumerate(words):
        inv.setdefault(w, []).append(i)
    return {"id": f"https://openalex.org/W{abs(hash(p.title)) % 10**8}", "doi": f"https://doi.org/{p.doi}",
            "display_name": p.title, "publication_year": p.year, "cited_by_count": 12, "is_retracted": p.retracted,
            "authorships": [{"author": {"display_name": a}} for a in p.authors],
            "primary_location": {"source": {"display_name": p.venue}, "landing_page_url": f"https://doi.org/{p.doi}"},
            "abstract_inverted_index": inv or None, "open_access": {"oa_url": None}}


def _s2(p: Paper) -> dict:
    return {"paperId": f"s2{abs(hash(p.title)) % 10**6}", "title": p.title, "year": p.year, "venue": p.venue,
            "externalIds": {"DOI": p.doi} if p.doi else {"ArXiv": p.arxiv_id},
            "authors": [{"name": a} for a in (p.s2_authors or p.authors)], "abstract": p.abstract,
            "citationCount": 5, "url": "https://www.semanticscholar.org/paper/x"}


def _atom(papers: list[Paper]) -> str:
    entries = "".join(
        f"<entry><id>http://arxiv.org/abs/{p.arxiv_id}v1</id><published>{p.year}-01-05T00:00:00Z</published>"
        f"<title>{p.title}</title><summary>{p.abstract}</summary>"
        + "".join(f"<author><name>{a}</name></author>" for a in p.authors) + "</entry>" for p in papers)
    return f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>'


class FakeScholarly:
    """fetch(url) -> (status, body). Records every URL so tests can check what left the computer."""

    def __init__(self, world=None, down: set[str] | None = None) -> None:
        self.world = WORLD if world is None else world
        self.down = down or set()
        self.urls: list[str] = []

    def in_db(self, db: str) -> list[Paper]:
        return [p for p in self.world if db in p.dbs]

    def __call__(self, url: str) -> tuple[int, str]:
        self.urls.append(url)
        u = urllib.parse.urlparse(url)
        host = u.netloc
        db = {"api.crossref.org": "crossref", "api.openalex.org": "openalex",
              "api.semanticscholar.org": "semanticscholar", "export.arxiv.org": "arxiv"}[host]
        if db in self.down:
            return 0, "connection refused"
        path = urllib.parse.unquote(u.path)
        if db == "crossref" and path.startswith("/works/"):
            p = REGISTRY.get(path[len("/works/"):].lower())
            return (200, json.dumps({"message": _cr_item(p)})) if p and p in self.world else (404, "")
        if db == "openalex" and path.startswith("/works/doi:"):
            p = REGISTRY.get(path[len("/works/doi:"):].lower())
            return (200, json.dumps(_oa_work(p))) if p and p in self.world else (404, "")
        q = urllib.parse.parse_qs(u.query)
        if db == "crossref":
            text = q.get("query.bibliographic", [""])[0]
            hits = [p for p in self.in_db(db) if _matches(text, p)]
            return 200, json.dumps({"message": {"items": [_cr_item(p) for p in hits]}})
        if db == "openalex":
            hits = [p for p in self.in_db(db) if _matches(q.get("search", [""])[0], p)]
            return 200, json.dumps({"results": [_oa_work(p) for p in hits]})
        if db == "semanticscholar":
            hits = [p for p in self.in_db(db) if _matches(q.get("query", [""])[0], p)]
            return 200, json.dumps({"total": len(hits), "data": [_s2(p) for p in hits]})
        hits = [p for p in self.in_db(db) if _matches(q.get("search_query", [""])[0].replace("all:", ""), p)]
        return 200, _atom(hits)


def _matches(query: str, p: Paper) -> bool:
    words = {w.lower() for w in query.replace(" AND ", " ").split() if len(w) > 3}
    hay = (p.title + " " + p.abstract).lower()
    return sum(w in hay for w in words) >= max(1, len(words) // 3)
