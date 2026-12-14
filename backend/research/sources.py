"""Source adapters for free scholarly indexes. Each adapter is independent: add a provider by adding
a class with `name`, `search()` and (optionally) `lookup_doi()`.

Privacy: only the search terms leave the computer. No email, name or key is sent. Requests carry a
generic User-Agent. Providers that rate-limit (429) or fail are reported in the search log and
skipped, never silently treated as "no results".

Endpoints (documented public APIs, no key needed):
  Crossref          https://api.crossref.org/works
  OpenAlex          https://api.openalex.org/works
  Semantic Scholar  https://api.semanticscholar.org/graph/v1/paper/search
  arXiv             https://export.arxiv.org/api/query  (Atom XML)"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Callable, Protocol

from backend.research.models import Record, norm_doi

UA = "AURA-research/1.0 (personal research assistant)"
Fetch = Callable[[str], tuple[int, str]]


def http_fetch(url: str, timeout: float = 20.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/atom+xml"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https hosts)
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except OSError as exc:
        return 0, str(exc)


class SourceError(RuntimeError):
    pass


class Source(Protocol):
    name: str

    def search(self, query: str, year_from: int | None, year_to: int | None, limit: int) -> list[Record]: ...


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


RETRY_CODES = {0, 429, 500, 502, 503, 504}  # 0 = timeout or connection error
RETRIES = 3
SLEEP = time.sleep  # tests replace this


def fetch_with_retry(fetch: Fetch, url: str) -> tuple[int, str]:
    """Back off on rate limits, timeouts and server errors (laptop run: Semantic Scholar 429s and
    OpenAlex/Crossref read timeouts). 1 s, 2 s, 4 s, then report the error honestly."""
    code, body = fetch(url)
    for attempt in range(RETRIES):
        if code not in RETRY_CODES:
            break
        SLEEP(2 ** attempt * (1.5 if code == 429 else 1.0))
        code, body = fetch(url)
    return code, body


def _get_json(fetch: Fetch, url: str, name: str) -> dict | None:
    code, body = fetch_with_retry(fetch, url)
    if code == 404:
        return None
    if code == 429:
        raise SourceError(f"{name} rate limit reached")
    if code != 200:
        raise SourceError(f"{name} answered {code or 'no connection'}{(': ' + body[:120]) if code == 0 else ''}")
    try:
        return json.loads(body)
    except ValueError as exc:
        raise SourceError(f"{name} returned unreadable data") from exc


def _strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


# ---- Crossref -----------------------------------------------------------------------------------
class Crossref:
    name = "crossref"
    base = "https://api.crossref.org/works"

    def __init__(self, fetch: Fetch = http_fetch) -> None:
        self.fetch = fetch

    def _record(self, it: dict) -> Record:
        parts = (it.get("issued") or it.get("published-print") or it.get("published-online") or {}).get("date-parts") or [[None]]
        year = parts[0][0] if parts and parts[0] else None
        authors = [" ".join(x for x in (a.get("given", ""), a.get("family", "")) if x).strip() or a.get("name", "")
                   for a in it.get("author", [])]
        # "updated-by" is set on the original work (Crossref + Retraction Watch data), "update-to" on the notice
        updates = it.get("updated-by", []) + it.get("update-to", [])
        retracted = any(u.get("type") in ("retraction", "removal", "withdrawal") for u in updates) or \
            it.get("type") == "retraction" or "retract" in " ".join(it.get("title") or []).lower()[:12]
        return Record(title=_strip_tags((it.get("title") or [""])[0]), authors=[a for a in authors if a], year=year,
                      venue=(it.get("container-title") or [""])[0], doi=norm_doi(it.get("DOI", "")),
                      url=it.get("URL", ""), abstract=_strip_tags(it.get("abstract", "")), source=self.name,
                      source_id=norm_doi(it.get("DOI", "")), retrieved_at=_now(),
                      citations=it.get("is-referenced-by-count"), retracted=retracted, found_in=[self.name])

    def search(self, query, year_from=None, year_to=None, limit=20):
        filt = []
        if year_from:
            filt.append(f"from-pub-date:{year_from}")
        if year_to:
            filt.append(f"until-pub-date:{year_to}")
        q = {"query.bibliographic": query, "rows": str(limit),
             "select": "DOI,title,author,issued,container-title,URL,abstract,type,is-referenced-by-count,update-to,updated-by"}
        if filt:
            q["filter"] = ",".join(filt)
        data = _get_json(self.fetch, f"{self.base}?{urllib.parse.urlencode(q)}", self.name) or {}
        return [self._record(it) for it in data.get("message", {}).get("items", []) if it.get("title")]

    def lookup_doi(self, doi: str) -> Record | None:
        data = _get_json(self.fetch, f"{self.base}/{urllib.parse.quote(norm_doi(doi), safe='/')}", self.name)
        return self._record(data["message"]) if data and data.get("message") else None


# ---- OpenAlex -----------------------------------------------------------------------------------
def _inverted_to_text(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = sorted((i, w) for w, idx in inv.items() for i in idx)
    return " ".join(w for _, w in pos)


class OpenAlex:
    name = "openalex"
    base = "https://api.openalex.org/works"

    def __init__(self, fetch: Fetch = http_fetch) -> None:
        self.fetch = fetch

    def _record(self, w: dict) -> Record:
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        return Record(title=_strip_tags(w.get("display_name") or w.get("title") or ""),
                      authors=[(a.get("author") or {}).get("display_name", "") for a in w.get("authorships", [])],
                      year=w.get("publication_year"), venue=src.get("display_name") or "",
                      doi=norm_doi(w.get("doi") or ""), url=loc.get("landing_page_url") or w.get("id", ""),
                      abstract=_inverted_to_text(w.get("abstract_inverted_index")), source=self.name,
                      source_id=w.get("id", ""), retrieved_at=_now(), citations=w.get("cited_by_count"),
                      retracted=bool(w.get("is_retracted")), oa_url=(w.get("open_access") or {}).get("oa_url") or "",
                      found_in=[self.name])

    def search(self, query, year_from=None, year_to=None, limit=20):
        q = {"search": query, "per-page": str(min(limit, 50))}
        if year_from or year_to:
            q["filter"] = f"publication_year:{year_from or ''}-{year_to or ''}"
        data = _get_json(self.fetch, f"{self.base}?{urllib.parse.urlencode(q)}", self.name) or {}
        return [self._record(w) for w in data.get("results", []) if w.get("display_name") or w.get("title")]

    def lookup_doi(self, doi: str) -> Record | None:
        data = _get_json(self.fetch, f"{self.base}/doi:{urllib.parse.quote(norm_doi(doi), safe='/')}", self.name)
        return self._record(data) if data and data.get("id") else None


# ---- Semantic Scholar ---------------------------------------------------------------------------
class SemanticScholar:
    name = "semanticscholar"
    base = "https://api.semanticscholar.org/graph/v1/paper/search"
    fields = "title,authors,year,venue,externalIds,url,abstract,citationCount,openAccessPdf,publicationTypes"

    def __init__(self, fetch: Fetch = http_fetch) -> None:
        self.fetch = fetch

    def search(self, query, year_from=None, year_to=None, limit=20):
        q = {"query": query, "limit": str(min(limit, 100)), "fields": self.fields}
        if year_from or year_to:
            q["year"] = f"{year_from or ''}-{year_to or ''}"
        data = _get_json(self.fetch, f"{self.base}?{urllib.parse.urlencode(q)}", self.name) or {}
        out = []
        for p in data.get("data") or []:
            if not p.get("title"):
                continue
            ext = p.get("externalIds") or {}
            out.append(Record(title=p["title"], authors=[a.get("name", "") for a in p.get("authors") or []],
                              year=p.get("year"), venue=p.get("venue") or "", doi=norm_doi(ext.get("DOI", "")),
                              url=p.get("url", ""), abstract=p.get("abstract") or "", source=self.name,
                              source_id=p.get("paperId", ""), retrieved_at=_now(), citations=p.get("citationCount"),
                              oa_url=(p.get("openAccessPdf") or {}).get("url", "") or "", found_in=[self.name]))
        return out


# ---- arXiv --------------------------------------------------------------------------------------
class Arxiv:
    name = "arxiv"
    base = "https://export.arxiv.org/api/query"
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

    def __init__(self, fetch: Fetch = http_fetch) -> None:
        self.fetch = fetch

    def search(self, query, year_from=None, year_to=None, limit=20):
        terms = " AND ".join(f"all:{w}" for w in re.findall(r"[A-Za-z0-9-]{3,}", query)[:8])
        url = f"{self.base}?{urllib.parse.urlencode({'search_query': terms, 'max_results': str(limit), 'sortBy': 'relevance'})}"
        code, body = fetch_with_retry(self.fetch, url)
        if code != 200:
            raise SourceError(f"arxiv answered {code or 'no connection'}")
        try:
            root = ET.fromstring(body)
        except ET.ParseError as exc:
            raise SourceError("arxiv returned unreadable data") from exc
        out = []
        for e in root.findall("a:entry", self.ns):
            title = re.sub(r"\s+", " ", e.findtext("a:title", "", self.ns)).strip()
            published = e.findtext("a:published", "", self.ns)
            year = int(published[:4]) if published[:4].isdigit() else None
            if (year_from and year and year < year_from) or (year_to and year and year > year_to):
                continue
            aid = e.findtext("a:id", "", self.ns)
            out.append(Record(title=title, authors=[a.findtext("a:name", "", self.ns) for a in e.findall("a:author", self.ns)],
                              year=year, venue="arXiv preprint", doi=norm_doi(e.findtext("arxiv:doi", "", self.ns)),
                              url=aid, abstract=re.sub(r"\s+", " ", e.findtext("a:summary", "", self.ns)).strip(),
                              source=self.name, source_id=aid.rsplit("/", 1)[-1], retrieved_at=_now(),
                              oa_url=aid.replace("/abs/", "/pdf/"), found_in=[self.name]))
        return out


def default_sources(fetch: Fetch = http_fetch) -> list:
    return [OpenAlex(fetch), Crossref(fetch), SemanticScholar(fetch), Arxiv(fetch)]
