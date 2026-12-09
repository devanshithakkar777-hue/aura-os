"""Citation verification, de-duplication and relevance ranking.

Rules (see docs/RESEARCH_QUALITY_STANDARDS.md):
- VERIFIED: the work was retrieved from a scholarly index AND its identity was confirmed independently:
  either the DOI resolves in a registry (Crossref or OpenAlex) to the same title (similarity >= 0.90),
  year (+/- 1 for online-first) and first author, or, with no DOI, two independent databases returned
  it with matching title, year and first author.
- PARTIALLY VERIFIED: the work exists in at least one index but a field could not be confirmed
  (no DOI and only one database, or the registry disagrees on year or first author).
- UNVERIFIED: nothing confirmed it, the DOI does not resolve, or the DOI belongs to a different paper.
A language model's opinion never changes a status: nothing in this module calls a model.
"""
from __future__ import annotations

import math
import re
from difflib import SequenceMatcher

from backend.research.models import PARTIAL, UNVERIFIED, VERIFIED, Record, norm_doi, norm_title, surname
from backend.research.sources import SourceError

TITLE_MATCH = 0.90
STOP = set("a an and are as at be by for from how in into is of on or the to with using via towards toward "
           "study review approach based new its their this that".split())


def title_sim(a: str, b: str) -> float:
    x, y = norm_title(a), norm_title(b)
    if not x or not y:
        return 0.0
    return SequenceMatcher(None, x, y).ratio()


def _year_ok(a: int | None, b: int | None) -> bool | None:
    if a is None or b is None:
        return None
    return abs(int(a) - int(b)) <= 1


def _author_ok(a: list[str], b: list[str]) -> bool | None:
    if not a or not b:
        return None
    return surname(a[0]) == surname(b[0]) or surname(a[0]) in {surname(x) for x in b[:3]}


def title_match(a: str, b: str) -> bool:
    """Same work? Character similarity alone is too lenient for long titles ("... financial advisory" vs
    "... financial planning" scores 0.92), so every word that differs must be a spelling variant
    (personalised/personalized, model/models), or one title must be the other minus a subtitle."""
    x, y = norm_title(a), norm_title(b)
    if not x or not y:
        return False
    if x == y:
        return True
    xs, ys = x.split(), y.split()
    short, long_ = sorted((xs, ys), key=len)
    if len(short) >= 6 and long_[: len(short)] == short:
        return True  # subtitle dropped
    if title_sim(a, b) < TITLE_MATCH:
        return False
    da, db = set(xs) - set(ys), set(ys) - set(xs)
    def has_variant(w: str, pool: set[str]) -> bool:
        return any(SequenceMatcher(None, w, v).ratio() >= 0.8 for v in pool)
    return all(has_variant(w, db) for w in da) and all(has_variant(w, da) for w in db)


def compare(claimed: Record, found: Record) -> dict:
    sim = title_sim(claimed.title, found.title)
    return {"title_similarity": round(sim, 3), "title": title_match(claimed.title, found.title),
            "year": _year_ok(claimed.year, found.year), "first_author": _author_ok(claimed.authors, found.authors)}


def _lookup(doi: str, registries: list) -> tuple[Record | None, list[str]]:
    errors = []
    for reg in registries:
        if not hasattr(reg, "lookup_doi"):
            continue
        try:
            hit = reg.lookup_doi(doi)
        except SourceError as exc:
            errors.append(str(exc))
            continue
        if hit:
            return hit, errors
    return None, errors


def verify_record(rec: Record, registries: list) -> Record:
    """Set rec.status and rec.checks. `registries` are sources with lookup_doi (Crossref, OpenAlex)."""
    checks: dict = {"databases": sorted(set(rec.found_in))}
    if rec.doi:
        hit, errors = _lookup(rec.doi, registries)
        if errors:
            checks["registry_errors"] = errors
        if hit is None:
            checks["doi"] = "unresolved" if not errors else "registry unreachable"
            # a work several databases agree on still exists, but the DOI is not confirmed
            rec.status = PARTIAL if len(set(rec.found_in)) >= 2 else UNVERIFIED
            rec.checks = checks
            return rec
        cmp = compare(rec, hit)
        checks.update(cmp, doi="resolves", registry=hit.source)
        rec.retracted = rec.retracted or hit.retracted
        if not cmp["title"]:
            checks["doi"] = "belongs to a different work"
            checks["registry_title"] = hit.title
            rec.status = UNVERIFIED
        elif cmp["year"] is not False and cmp["first_author"] is not False:
            rec.status = VERIFIED
            # take the registry's metadata as the record of truth
            rec.year = hit.year or rec.year
            rec.authors = hit.authors or rec.authors
            rec.venue = hit.venue or rec.venue
        else:
            rec.status = PARTIAL
            checks["registry_year"], checks["registry_authors"] = hit.year, hit.authors[:3]
    else:
        n = len(set(rec.found_in))
        checks["doi"] = "none"
        rec.status = VERIFIED if n >= 2 and rec.checks.get("cross_db_agree", True) else PARTIAL
    if rec.retracted:
        checks["retracted"] = True
    rec.checks = checks
    return rec


def verify_citation(claimed: Record, registries: list, sources: list) -> Record:
    """Check a citation someone else wrote (a model, a draft, the user): never trust it as given."""
    if claimed.doi:
        claimed.found_in = []
        rec = verify_record(claimed, registries)
        if rec.status != UNVERIFIED or rec.checks.get("doi") == "belongs to a different work":
            return rec
    # no DOI, or a DOI nothing resolves: look the title up
    best, best_sim = None, 0.0
    for src in sources:
        try:
            hits = src.search(claimed.title, None, None, 5)
        except SourceError:
            continue
        for h in hits:
            s = title_sim(claimed.title, h.title)
            if s > best_sim:
                best, best_sim = h, s
    if best is None or not title_match(claimed.title, best.title):
        claimed.status = UNVERIFIED
        claimed.checks = {**claimed.checks, "title_search": "no matching work found",
                          "closest_title": best.title if best else "", "closest_similarity": round(best_sim, 3)}
        return claimed
    cmp = compare(claimed, best)
    if cmp["year"] is False or cmp["first_author"] is False:
        claimed.status = PARTIAL if claimed.doi == "" else UNVERIFIED
        claimed.checks = {**claimed.checks, **cmp, "matched": best.title, "matched_year": best.year,
                          "matched_authors": best.authors[:3]}
        return claimed
    best.found_in = sorted(set(best.found_in))
    rec = verify_record(best, registries) if best.doi else best
    if not best.doi:
        rec.status = PARTIAL
        rec.checks = {"doi": "none", "databases": rec.found_in}
    rec.checks = {**rec.checks, "claimed_doi": claimed.doi or "", "matched_by": "title"}
    return rec


def dedupe(records: list[Record]) -> tuple[list[Record], int]:
    """Merge the same work returned by several databases. Key: DOI, else title + year.
    Similar but different titles stay separate (exact normalised match only)."""
    by_key: dict[str, Record] = {}
    order: list[str] = []
    title_key: dict[str, str] = {}
    merged = 0
    for r in records:
        tk = f"t:{norm_title(r.title)}|{r.year}"
        key = f"d:{r.doi}" if r.doi else tk
        existing = by_key.get(key)
        if existing is None and tk in title_key:
            other = by_key[title_key[tk]]
            if not (other.doi and r.doi):  # same title + year and no conflicting DOIs
                existing = other
        if existing is None:
            by_key[key] = r
            order.append(key)
            title_key.setdefault(tk, key)
            continue
        merged += 1
        e = existing
        if e.year and r.year and e.year != r.year:
            e.checks["cross_db_agree"] = False
        e.found_in = sorted(set(e.found_in) | set(r.found_in))
        e.doi = e.doi or r.doi
        if len(r.abstract) > len(e.abstract):
            e.abstract = r.abstract
        e.citations = max([c for c in (e.citations, r.citations) if c is not None], default=None)
        e.retracted = e.retracted or r.retracted
        e.oa_url = e.oa_url or r.oa_url
        e.venue = e.venue or r.venue
        e.authors = e.authors or r.authors
    return [by_key[k] for k in order], merged


def terms(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-]+", text.lower()) if w not in STOP and len(w) > 2]


def rank(records: list[Record], question: str) -> list[Record]:
    q = set(terms(question))
    for r in records:
        t, a = set(terms(r.title)), set(terms(r.abstract))
        overlap = (2 * len(q & t) + len(q & a)) / (3 * max(len(q), 1))
        r.relevance = round(min(1.0, overlap) + 0.05 * math.log10(1 + (r.citations or 0)), 3)
    return sorted(records, key=lambda r: (-r.relevance, -(r.year or 0)))


def support_score(claim: str, rec: Record) -> float:
    """Share of the claim's content words found in the source's title + abstract. Lexical only:
    a weak signal to flag, never proof."""
    c = set(terms(claim))
    if not c:
        return 1.0
    pool = set(terms(rec.title + " " + rec.abstract))
    return round(len(c & pool) / len(c), 3)


def doi_like(text: str) -> list[str]:
    return [norm_doi(d) for d in re.findall(r"10\.\d{4,9}/[^\s\"<>\])]+", text)]
