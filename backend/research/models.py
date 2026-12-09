from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

VERIFIED, PARTIAL, UNVERIFIED = "verified", "partially_verified", "unverified"
# what AURA actually had in hand: never present an abstract as a full-text review
ACCESS_METADATA, ACCESS_ABSTRACT, ACCESS_FULLTEXT = "metadata only", "abstract", "full text"


@dataclass
class Record:
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str = ""
    url: str = ""
    abstract: str = ""
    source: str = ""  # crossref | openalex | semanticscholar | arxiv
    source_id: str = ""
    retrieved_at: str = ""
    citations: int | None = None
    retracted: bool = False
    oa_url: str = ""
    found_in: list[str] = field(default_factory=list)  # every database that returned it
    status: str = UNVERIFIED
    checks: dict = field(default_factory=dict)  # what was confirmed, field by field
    relevance: float = 0.0
    id: str = ""  # S1, S2 ... in the report

    @property
    def access(self) -> str:
        return ACCESS_ABSTRACT if self.abstract else ACCESS_METADATA

    def as_dict(self) -> dict:
        d = asdict(self)
        d["access"] = self.access
        return d


def norm_doi(doi: str) -> str:
    d = (doi or "").strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", d)
    return d.rstrip(".")


def norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def surname(name: str) -> str:
    n = (name or "").strip()
    if "," in n:
        n = n.split(",")[0]
    else:
        n = n.split()[-1] if n.split() else ""
    return norm_title(n)
