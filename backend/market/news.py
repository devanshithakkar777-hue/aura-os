"""News ingestion: fetch enabled feeds, dedupe, tag, cluster into stories, verify."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from backend.market import feeds as F
from backend.market import newsproc as P
from backend.market.evidence import assess, inspect_source, publish
from backend.market.net import Fetch, describe, get_with_retry
from backend.market.store import MarketStore, dumps, new_id, now_iso

CLUSTER_WINDOW_H = 72


class NewsEngine:
    def __init__(self, store: MarketStore, fetch: Fetch, evidence=None) -> None:
        self.s, self.fetch, self.evidence = store, fetch, evidence
        self.seed()

    # ---- feeds -------------------------------------------------------------------------------
    def seed(self) -> None:
        if self.s.meta("feeds_seeded"):
            return
        for fid, name, url, kind, owner, tier, region, topics in F.DEFAULT_FEEDS:
            self.s.run("INSERT OR IGNORE INTO feeds(id,name,url,kind,owner,tier,region,topics,licence,builtin) "
                       "VALUES(?,?,?,?,?,?,?,?,?,1)", (fid, name, url, kind, owner, tier, region, dumps(topics), F.LICENCE[kind]))
        self.s.meta("feeds_seeded", "1")

    def feeds(self) -> list[dict]:
        return self.s.all("SELECT * FROM feeds ORDER BY builtin DESC, tier, name")

    def add_feed(self, name: str, url: str, tier: str = "other", region: str = "global", topics: list[str] | None = None) -> dict:
        kind = "gdelt" if url.startswith("gdelt:") else "rss"
        if kind == "rss" and not url.startswith("https://"):
            raise ValueError("feed address must start with https://")
        owner, auto_tier = F.owner_and_tier(F.domain_of(url)) if kind == "rss" else ("GDELT Project (aggregator)", "aggregator")
        fid = new_id("feed")
        self.s.run("INSERT INTO feeds(id,name,url,kind,owner,tier,region,topics,licence) VALUES(?,?,?,?,?,?,?,?,?)",
                   (fid, name, url, kind, owner, auto_tier if tier == "auto" else tier, region, dumps(topics or []), F.LICENCE[kind]))
        return self.s.one("SELECT * FROM feeds WHERE id=?", (fid,))  # type: ignore[return-value]

    def set_enabled(self, fid: str, enabled: bool) -> dict:
        if not self.s.run("UPDATE feeds SET enabled=? WHERE id=?", (int(enabled), fid)):
            raise ValueError("feed not found")
        return self.s.one("SELECT * FROM feeds WHERE id=?", (fid,))  # type: ignore[return-value]

    def remove_feed(self, fid: str) -> None:
        if not self.s.run("DELETE FROM feeds WHERE id=? AND builtin=0", (fid,)):
            raise ValueError("feed not found or built-in (disable built-in feeds instead)")

    # ---- follows -----------------------------------------------------------------------------
    def follows(self) -> list[dict]:
        return self.s.all("SELECT * FROM follows ORDER BY kind, value")

    def follow(self, kind: str, value: str) -> dict:
        if kind not in ("company", "sector", "country", "person", "topic", "keyword", "event"):
            raise ValueError("kind must be company, sector, country, person, topic, keyword or event")
        v = value.strip()
        if not v:
            raise ValueError("value is required")
        self.s.run("INSERT OR IGNORE INTO follows(id,kind,value,created_at) VALUES(?,?,?,?)", (new_id("fol"), kind, v, now_iso()))
        return self.s.one("SELECT * FROM follows WHERE kind=? AND value=?", (kind, v))  # type: ignore[return-value]

    def unfollow(self, fid: str) -> None:
        if not self.s.run("DELETE FROM follows WHERE id=?", (fid,)):
            raise ValueError("follow not found")

    def _follow_ids(self) -> tuple[set[str], dict[str, list[str]]]:
        ids, aliases = set(), {}
        for f in self.follows():
            ids.add(f["value"].upper() if f["kind"] == "company" else f["value"])
            if f["kind"] in ("person", "keyword", "event"):
                aliases[f["value"]] = [f["value"]]
        return ids, aliases

    # ---- ingestion ---------------------------------------------------------------------------
    def refresh(self, feed_ids: list[str] | None = None, timespan: str = "1d") -> dict:
        report = {"started_at": now_iso(), "feeds": [], "new_articles": 0, "duplicates": 0}
        rows = [f for f in self.feeds() if f["enabled"] and (not feed_ids or f["id"] in feed_ids)]
        follow_ids, aliases = self._follow_ids()
        for f in rows:
            items, status = self._fetch_feed(f, timespan)
            n_new = n_dup = 0
            for it in items:
                r = self._ingest(it, f, follow_ids, aliases)
                n_new += r == "new"
                n_dup += r == "dup"
            self.s.run("UPDATE feeds SET last_fetch=?, last_status=?, last_count=? WHERE id=?", (now_iso(), status, len(items), f["id"]))
            report["feeds"].append({"id": f["id"], "name": f["name"], "status": status, "items": len(items), "new": n_new})
            report["new_articles"] += n_new
            report["duplicates"] += n_dup
        report["clusters_updated"] = self.recluster()
        report["finished_at"] = now_iso()
        report["credit"] = F.GDELT_CREDIT if any(f["kind"] == "gdelt" for f in rows) else None
        return report

    def _fetch_feed(self, f: dict, timespan: str) -> tuple[list[F.RawItem], str]:
        if f["kind"] == "gdelt":
            code, body = get_with_retry(self.fetch, F.gdelt_url(f["url"].removeprefix("gdelt:"), timespan))
            if code != 200:
                return [], describe(code, body)
            try:
                return F.parse_gdelt(json.loads(body)), "ok"
            except (json.JSONDecodeError, AttributeError):
                return [], "GDELT answered with something that is not JSON (often a query error message)"
        code, body = get_with_retry(self.fetch, f["url"])
        if code != 200:
            return [], describe(code, body)
        try:
            return F.parse_feed(body, f["name"]), "ok"
        except ValueError as exc:
            return [], str(exc)

    def ingest_items(self, items: list[F.RawItem], feed: dict) -> dict:
        follow_ids, aliases = self._follow_ids()
        res = [self._ingest(i, feed, follow_ids, aliases) for i in items]
        n = self.recluster()
        return {"new": res.count("new"), "duplicates": res.count("dup"), "clusters_updated": n}

    def _ingest(self, it: F.RawItem, feed: dict, follow_ids: set[str], aliases: dict) -> str:
        url = F.canonical_url(it.url)
        if self.s.one("SELECT 1 FROM articles WHERE url=?", (url,)):
            return "dup"
        domain = it.domain or F.domain_of(url)
        if feed["kind"] == "rss" and F.domain_of(feed["url"]).split(".")[-2:] == domain.split(".")[-2:]:
            owner, tier = feed["owner"], feed["tier"]
        else:
            owner, tier = F.owner_and_tier(domain)
        t = P.tag(it.title, it.summary, tier, follow_ids, aliases)
        fp = P.fingerprint(it.title)
        syn = None
        twin = self.s.one("SELECT id FROM articles WHERE fingerprint=? LIMIT 1", (fp,))
        if twin:
            syn = twin["id"]
        else:
            recent = self.s.all("SELECT id, title FROM articles WHERE fetched_at >= ? ORDER BY fetched_at DESC LIMIT 800",
                                ((datetime.now(timezone.utc) - timedelta(hours=CLUSTER_WINDOW_H)).isoformat(timespec="seconds"),))
            sh = P.shingles(it.title)
            for r in recent:
                if P.similarity(sh, P.shingles(r["title"])) >= P.SYNDICATION:
                    syn = r["id"]
                    break
        self.s.run(
            "INSERT INTO articles(id,url,title,summary,source_name,domain,owner,tier,feed_id,published_at,fetched_at,region,"
            "topics,entities,symbols,sentiment,claim_type,importance,relevance,fingerprint,syndicated_of) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id("art"), url, it.title[:400], it.summary[:600], it.source_name or feed["name"], domain, owner, tier, feed["id"],
             it.published_at, now_iso(), it.country or feed.get("region"), dumps(t.topics), dumps(t.entities), dumps(t.symbols),
             t.sentiment, t.claim_type, t.importance, t.relevance, fp, syn))
        return "new"

    # ---- clustering --------------------------------------------------------------------------
    def recluster(self) -> int:
        """Attach unclustered articles to an existing story (headline similarity or shared
        company + topic within 72 h) or start a new one, then refresh each touched story."""
        from backend.market.impact import detect_event_types
        loose = self.s.all("SELECT * FROM articles WHERE cluster_id IS NULL ORDER BY COALESCE(published_at, fetched_at)")
        since = (datetime.now(timezone.utc) - timedelta(hours=CLUSTER_WINDOW_H * 2)).isoformat(timespec="seconds")
        touched: set[str] = set()
        cands = self.s.all("SELECT id, headline, symbols, topics FROM clusters WHERE last_seen >= ?", (since,))
        for a in loose:
            sh = P.shingles(a["title"])
            best, score = None, 0.0
            if a["syndicated_of"]:
                tw = self.s.one("SELECT cluster_id FROM articles WHERE id=?", (a["syndicated_of"],))
                best = tw["cluster_id"] if tw else None
                score = 1.0 if best else 0.0
            if not best:
                for c in cands:
                    sim = P.similarity(sh, P.shingles(c["headline"]))
                    if set(a["symbols"]) & set(c["symbols"]) and set(a["topics"]) & set(c["topics"]):
                        sim = max(sim, 0.25 + sim)
                    if sim > score:
                        best, score = c["id"], sim
            if not best or score < P.SAME_STORY:
                best = new_id("story")
                ts = a["published_at"] or a["fetched_at"]
                self.s.run("INSERT INTO clusters(id, headline, first_seen, last_seen) VALUES(?,?,?,?)", (best, a["title"], ts, ts))
                cands.append({"id": best, "headline": a["title"], "symbols": a["symbols"], "topics": a["topics"]})
            self.s.run("UPDATE articles SET cluster_id=? WHERE id=?", (best, a["id"]))
            touched.add(best)
        for cid in touched:
            arts = self.s.all("SELECT * FROM articles WHERE cluster_id=? ORDER BY COALESCE(published_at, fetched_at)", (cid,))
            ev = assess(arts, now_iso())
            prev = self.s.one("SELECT claim_id, evidence FROM clusters WHERE id=?", (cid,))
            claim_id = publish(self.evidence, prev["claim_id"] if prev else None, ev, arts)
            topics = sorted({t for a in arts for t in a["topics"]})
            ents = {(e["type"], e["id"]): e for a in arts for e in a["entities"]}
            syms = sorted({s for a in arts for s in a["symbols"]})
            owners = {a["owner"] for a in arts if not a["syndicated_of"]}
            text = " ".join(a["title"] + " " + a["summary"] for a in arts)
            ev_types = detect_event_types(text)
            imp = max(a["importance"] for a in arts) + min(0.2, 0.05 * (len(owners) - 1))
            if ev.status == "verified_official":
                imp += 0.1
            ts = [a["published_at"] or a["fetched_at"] for a in arts]
            self.s.run("UPDATE clusters SET headline=?, first_seen=?, last_seen=?, n_articles=?, n_owners=?, has_official=?, status=?,"
                       " topics=?, entities=?, symbols=?, event_types=?, sentiment=?, importance=?, relevance=?, conflicts=?, evidence=?, claim_id=? WHERE id=?",
                       (ev.claim, min(ts), max(ts), len(arts), len(owners), int(ev.status == "verified_official"), ev.status,
                        dumps(topics), dumps(list(ents.values())), dumps(syms), dumps(ev_types),
                        round(sum(a["sentiment"] for a in arts) / len(arts), 3), round(min(1.0, imp), 3),
                        max(a["relevance"] for a in arts), dumps(ev.conflicts), dumps({"status": ev.status, "notes": ev.notes,
                                                                                         "sources": ev.sources, "checked_at": ev.checked_at,
                                                                                         "inspected": (prev["evidence"] or {}).get("inspected", []) if prev and isinstance(prev["evidence"], dict) else []}), claim_id, cid))
        return len(touched)

    # ---- queries -----------------------------------------------------------------------------
    def stories(self, topic: str | None = None, region: str | None = None, entity: str | None = None, status: str | None = None,
                q: str | None = None, since_hours: int | None = None, min_relevance: float = 0, limit: int = 50) -> list[dict]:
        sql, args = "SELECT * FROM clusters WHERE relevance >= ?", [min_relevance]
        if since_hours:
            sql += " AND last_seen >= ?"
            args.append((datetime.now(timezone.utc) - timedelta(hours=since_hours)).isoformat(timespec="seconds"))
        if status:
            sql += " AND status = ?"
            args.append(status)
        if q:
            sql += " AND headline LIKE ?"
            args.append(f"%{q}%")
        rows = self.s.all(sql + " ORDER BY importance DESC, last_seen DESC LIMIT 1000", args)
        out = []
        for r in rows:
            if topic and topic not in r["topics"]:
                continue
            if entity and entity not in r["symbols"] and not any(e["id"] == entity for e in r["entities"]):
                continue
            if region and region != "global":
                ids = {e["id"] for e in r["entities"] if e["type"] == "country"}
                regs = {a["region"] for a in self.s.all("SELECT region FROM articles WHERE cluster_id=?", (r["id"],))}
                if region not in ids and region not in regs:
                    continue
            out.append(r)
            if len(out) >= limit:
                break
        return out

    def story(self, cid: str) -> dict:
        c = self.s.one("SELECT * FROM clusters WHERE id=?", (cid,))
        if not c:
            raise ValueError("story not found")
        c["articles"] = self.s.all("SELECT id,url,title,summary,source_name,domain,owner,tier,published_at,claim_type,sentiment,"
                                   "syndicated_of FROM articles WHERE cluster_id=? ORDER BY COALESCE(published_at, fetched_at)", (cid,))
        return c

    def articles(self, symbol: str | None = None, since: str | None = None, until: str | None = None, limit: int = 200) -> list[dict]:
        sql, args = "SELECT * FROM articles WHERE 1=1", []
        if symbol:
            sql += " AND symbols LIKE ?"
            args.append(f'%"{symbol}"%')
        if since:
            sql += " AND COALESCE(published_at, fetched_at) >= ?"
            args.append(since)
        if until:
            sql += " AND COALESCE(published_at, fetched_at) < ?"
            args.append(until)
        return self.s.all(sql + " ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ?", args + [limit])

    def verify_story(self, cid: str, max_sources: int = 4) -> dict:
        """Open up to N original articles (official and independent publishers first) and record
        what each page itself says: reachable, paywalled, its own publication date."""
        c = self.story(cid)
        seen, picks = set(), []
        for a in sorted(c["articles"], key=lambda a: ({"official": 0, "established": 1}.get(a["tier"], 2))):
            if a["owner"] in seen or a["syndicated_of"]:
                continue
            seen.add(a["owner"])
            picks.append(a)
        inspected = [inspect_source(self.fetch, a["url"], now_iso()) | {"owner": a["owner"], "feed_published_at": a["published_at"]}
                     for a in picks[:max_sources]]
        for i in inspected:
            fp, pp = i.get("feed_published_at"), i.get("published_at_page")
            if fp and pp and abs((datetime.fromisoformat(fp) - datetime.fromisoformat(pp)).total_seconds()) > 36 * 3600:
                i["date_mismatch"] = True
        ev = c["evidence"] if isinstance(c["evidence"], dict) else {}
        ev["inspected"] = inspected
        ev["inspected_at"] = now_iso()
        ok = sum(1 for i in inspected if i["access"] == "ok")
        ev["inspection_summary"] = f"{ok} of {len(inspected)} original sources opened and checked"
        arts = self.s.all("SELECT * FROM articles WHERE cluster_id=?", (cid,))
        claim_id = publish(self.evidence, c.get("claim_id"), assess(arts, now_iso()), arts, inspected)
        self.s.run("UPDATE clusters SET evidence=?, claim_id=? WHERE id=?", (dumps(ev), claim_id, cid))
        return self.story(cid)
