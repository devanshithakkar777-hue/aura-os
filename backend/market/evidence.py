"""Source and evidence verification for news stories.

Every story's sources and its verification verdict are also written to AURA's shared Evidence &
Source layer (backend/evidence, scope "market"), so Research, Market and other domains share one
source store, one audit log and one export. `publish()` below is the only place that does it.

Status of a story (cluster), strongest first:
  verified_official   an official source (regulator, central bank, exchange, government) published it
  corroborated        at least two independent publishers (different owners) report it
  single_source       one publisher only; treat as unconfirmed
  rumour              the reporting itself attributes it to unnamed sources / talks / speculation
  opinion             commentary, not reporting
  conflicting         independent reports disagree (flag shown alongside the status)
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Iterable

from backend.market.net import Fetch, describe, get_with_retry

STATUS_ORDER = ["verified_official", "corroborated", "single_source", "rumour", "opinion"]


@dataclass
class Source:
    url: str
    domain: str
    owner: str
    tier: str
    published_at: str | None
    retrieved_at: str | None = None
    access: str = "listed"  # listed (seen in a feed) | ok | not_accessible | unreachable


@dataclass
class Evidence:
    claim: str
    status: str
    sources: list[dict] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    checked_at: str = ""
    checker: str = "market.evidence"
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


_NUM = re.compile(r"(\d+(?:\.\d+)?)\s?(%|per cent|percent|bps|basis points)")


def _numbers(text: str) -> set[str]:
    return {m.group(1) + ("%" if m.group(2) in ("%", "per cent", "percent") else "bps") for m in _NUM.finditer(text.lower())}


def assess(articles: Iterable[dict], now: str) -> Evidence:
    arts = list(articles)
    if not arts:
        return Evidence(claim="", status="single_source", checked_at=now)
    lead = sorted(arts, key=lambda a: ({"official": 0, "established": 1}.get(a["tier"], 2), a.get("published_at") or ""))[0]
    owners = {}
    for a in arts:
        if a.get("syndicated_of"):
            continue
        owners.setdefault(a["owner"], a)
    types = [a["claim_type"] for a in arts]
    notes: list[str] = []
    if any(a["tier"] == "official" for a in arts):
        status = "verified_official"
    elif len([o for o, a in owners.items() if a["tier"] in ("established", "official", "aggregator", "other")]) >= 2 \
            and not all(t in ("rumour", "opinion") for t in types):
        status = "corroborated"
    elif all(t == "opinion" for t in types):
        status = "opinion"
    elif any(t == "rumour" for t in types):
        status = "rumour"
    else:
        status = "single_source"
    synd = sum(1 for a in arts if a.get("syndicated_of"))
    if synd:
        notes.append(f"{synd} syndicated or duplicate copies not counted as independent")
    if len(owners) < len({a["domain"] for a in arts}):
        notes.append("some outlets share an owner and count once")
    conflicts: list[str] = []
    pos = [a for a in owners.values() if a["sentiment"] >= 0.3]
    neg = [a for a in owners.values() if a["sentiment"] <= -0.3]
    if pos and neg:
        conflicts.append(f"tone disagrees: {pos[0]['domain']} reads positive, {neg[0]['domain']} reads negative")
    nums = {a["domain"]: _numbers(a["title"] + " " + a.get("summary", "")) for a in owners.values()}
    with_nums = {d: n for d, n in nums.items() if n}
    if len(with_nums) >= 2:
        sets = list(with_nums.values())
        if not set.intersection(*sets) and all(len(s) == 1 for s in sets):
            conflicts.append("reported figures differ: " + "; ".join(f"{d} {', '.join(sorted(n))}" for d, n in with_nums.items()))
    srcs = [asdict(Source(url=a["url"], domain=a["domain"], owner=a["owner"], tier=a["tier"],
                          published_at=a.get("published_at"))) for a in arts]
    return Evidence(claim=lead["title"], status=status, sources=srcs, conflicts=conflicts, checked_at=now, notes=notes)


_META = {
    "published": re.compile(r'<meta[^>]+(?:property|name|itemprop)=["\'](?:article:published_time|datePublished|pubdate|publish-date|og:published_time)["\'][^>]*content=["\']([^"\']+)', re.I),
    "title": re.compile(r'<meta[^>]+property=["\']og:title["\'][^>]*content=["\']([^"\']+)', re.I),
}


def inspect_source(fetch: Fetch, url: str, now: str) -> dict:
    """Open the original article to confirm it exists and read its own publication date. Only
    metadata is kept. Paywalled or blocked pages are recorded as such, not bypassed."""
    code, body = get_with_retry(fetch, url, retries=1)
    out = {"url": url, "retrieved_at": now, "http": code, "access": "ok" if code == 200 else
           ("not_accessible" if code in (401, 402, 403, 451) else "unreachable"), "detail": describe(code, body)}
    if code == 200:
        from backend.market.feeds import parse_date
        m = _META["published"].search(body)
        out["published_at_page"] = parse_date(m.group(1)) if m else None
        t = _META["title"].search(body)
        out["title_page"] = t.group(1)[:300] if t else None
        if re.search(r"(subscribe to (continue|read)|paywall|premium story|for subscribers)", body[:200000], re.I):
            out["paywall_hint"] = True
    return out


KIND = {"official": "official", "established": "established", "aggregator": "aggregator", "other": "news"}
ACCESS = {"ok": "ok", "not_accessible": "paywalled", "unreachable": "unreachable"}


def shared_status(status: str, conflicts: list[str]) -> str:
    if conflicts and status not in ("verified_official",):
        return "conflicting"
    return status


def publish(store, claim_id: str | None, ev: Evidence, articles: list[dict], inspected: list[dict] | None = None) -> str | None:
    """Write sources + the story claim to the shared Evidence layer. Returns the claim id.
    `store` is backend.evidence.EvidenceStore or None (standalone use and some tests)."""
    if store is None:
        return claim_id
    from backend.evidence.store import SourceIn
    insp = {i["url"]: i for i in inspected or []}
    ids = []
    for a in articles:
        i = insp.get(a["url"])
        s = store.add_source(SourceIn(
            scope="market", url=a["url"], title=a["title"][:500], publisher=a.get("source_name") or a["domain"],
            owner_group=a["owner"], kind=KIND.get(a["tier"], "other"), published_on=a.get("published_at"),
            access=ACCESS.get(i["access"], "unreachable") if i else "metadata",
            meta={"claim_type": a.get("claim_type"), "syndicated": bool(a.get("syndicated_of"))} | (
                {"page_published_at": i.get("published_at_page"), "http": i.get("http")} if i else {})), actor="market.verify")
        ids.append(s["id"])
    status = shared_status(ev.status, ev.conflicts)
    detail = {"market_status": ev.status, "conflicts": ev.conflicts, "notes": ev.notes}
    if claim_id and store.claim(claim_id):
        with store.db.connect() as conn:
            conn.executemany("INSERT OR IGNORE INTO ev_claim_sources (claim_id, source_id) VALUES (?, ?)",
                             [(claim_id, s) for s in ids])
        store.recheck(claim_id, status, "market.verify", detail)
        return claim_id
    return store.add_claim("market", ev.claim, ids, status, "market.verify", detail)["id"]
