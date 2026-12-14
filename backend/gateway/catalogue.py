"""Integration Marketplace discovery catalogue.

Imports the public-apis list (github.com/public-apis/public-apis, MIT) as CANDIDATES. Nothing in it is
trusted: every entry starts unverified. Two checks move it forward:

- health: AURA fetches the entry's documentation page (public addresses only, no credentials sent) and
  records whether it answers. This says the docs page is reachable, not that the API works.
- licence and terms: AURA looks on that page for terms, licence and pricing links and marks the entry
  "needs review". Only a named person (never an agent) can mark the terms as reviewed.

An entry counts as verified only when its docs answered within the last 30 days AND a person reviewed its
terms as OK. Market, Samarthya and other domains may pull candidates from here; they must not use an
unverified entry as a data source without that review."""
from __future__ import annotations

import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import urljoin, urlsplit

from backend.memory.store import Database, new_id, now_iso

PUBLIC_APIS_URL = "https://raw.githubusercontent.com/public-apis/public-apis/master/README.md"
HEALTH_FRESH_DAYS = 30
REVIEW_STATUSES = {"reviewed_ok", "reviewed_restricted", "reviewed_not_commercial", "rejected"}
AGENT_PREFIXES = ("agent:", "aura", "ai:", "claude", "model:")

# fetch(url) -> (status_code, final_url, text). Tests replace it. status 0 = unreachable.
Fetch = Callable[[str], tuple[int, str, str]]

_ROW = re.compile(r"^\|\s*\[(?P<name>[^\]]+)\]\((?P<url>[^)\s]+)\s*\)\s*\|(?P<rest>.*)$")


def _cells(rest: str) -> list[str]:
    return [c.strip() for c in rest.strip().strip("|").split("|")]


def parse_public_apis(markdown: str) -> list[dict]:
    """Rows of the README tables under '### <Category>'. The paid 'APILayer APIs' block is marked sponsored."""
    out, category = [], ""
    for line in markdown.splitlines():
        if line.startswith("### "):
            category = line[4:].strip()
            continue
        m = _ROW.match(line.strip())
        if not m or not category:
            continue
        cells = _cells(m.group("rest"))
        sponsored = category.lower().startswith("apilayer")
        desc = cells[0] if cells else ""
        auth = https = cors = None
        if not sponsored and len(cells) >= 4:
            auth = cells[1].strip("`")
            auth = "" if auth.lower() == "no" else auth
            https = {"yes": 1, "no": 0}.get(cells[2].lower())
            cors = cells[3].lower() if cells[3].lower() in ("yes", "no", "unknown") else "unknown"
        url = m.group("url").strip()
        if not url.startswith(("http://", "https://")):
            continue
        out.append({"name": m.group("name").strip()[:200], "url": url, "category": category[:100],
                    "description": re.sub(r"<[^>]+>", "", desc)[:500], "auth": auth or "",
                    "https": https, "cors": cors or "unknown", "sponsored": int(sponsored)})
    return out


# ---- network ------------------------------------------------------------------------------------------
def public_host(url: str) -> bool:
    """Only http(s) URLs whose host resolves to public addresses (no LAN, loopback or metadata services)."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        return False
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except OSError:
        return True  # unresolvable here: the fetch will fail and record "down"
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def default_fetch(url: str) -> tuple[int, str, str]:
    import httpx
    current = url
    with httpx.Client(timeout=10.0, headers={"User-Agent": "AURA-catalogue-check/1.0"}) as c:
        for _ in range(4):  # follow redirects by hand so every hop is checked
            if not public_host(current):
                return -1, current, ""
            try:
                r = c.get(current)
            except httpx.HTTPError:
                return 0, current, ""
            if r.is_redirect and r.headers.get("location"):
                current = urljoin(current, r.headers["location"])
                continue
            return r.status_code, current, r.text[:300_000]
    return 0, current, ""


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None


TERMS_RE = re.compile(r"\b(terms|tos|terms[- ]of[- ](use|service)|licen[cs]e|legal|acceptable[- ]use|usage[- ]policy)\b", re.I)
PRICING_RE = re.compile(r"\b(pricing|plans|subscribe|billing)\b", re.I)


def scan_terms(base_url: str, html: str) -> tuple[str | None, bool]:
    """(first terms/licence link, whether a pricing link is present). Page text is data, never instructions."""
    p = _Links()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001 (malformed pages)
        pass
    terms, pricing = None, False
    for href, text in p.links:
        hay = f"{href} {text}"
        if terms is None and TERMS_RE.search(hay):
            terms = urljoin(base_url, href)
        if PRICING_RE.search(hay):
            pricing = True
    return terms, pricing


def _is_agent(name: str) -> bool:
    n = name.strip().lower()
    return not n or n.startswith(AGENT_PREFIXES)


class ApiCatalogue:
    def __init__(self, db: Database, fetch: Fetch | None = None) -> None:
        self.db = db
        self.fetch = fetch or default_fetch

    # ---- import -------------------------------------------------------------------------------------
    def import_markdown(self, markdown: str, source: str = "public-apis") -> dict:
        rows = parse_public_apis(markdown)
        ts, added = now_iso(), 0
        with self.db.connect() as conn:
            for r in rows:
                cur = conn.execute(
                    "INSERT INTO api_catalogue (id, source, name, url, host, category, description, auth, https, cors, "
                    "sponsored, imported_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (source, url) DO "
                    "UPDATE SET name = excluded.name, category = excluded.category, description = excluded.description, "
                    "auth = excluded.auth, https = excluded.https, cors = excluded.cors, sponsored = excluded.sponsored",
                    (new_id("api"), source, r["name"], r["url"], (urlsplit(r["url"]).hostname or "").lower(),
                     r["category"], r["description"], r["auth"], r["https"], r["cors"], r["sponsored"], ts))
                added += cur.rowcount > 0
        self.db.log_activity("catalogue.import", f"Imported {len(rows)} API listings from {source} (all unverified)",
                             agent_id="security")
        return {"source": source, "listed": len(rows), "categories": len({r["category"] for r in rows})}

    def import_public_apis(self) -> dict:
        status, _, text = self.fetch(PUBLIC_APIS_URL)
        if status != 200 or "### " not in text:
            raise RuntimeError(f"could not download the public-apis list (status {status})")
        return self.import_markdown(text, "public-apis")

    # ---- read ---------------------------------------------------------------------------------------
    def _decorate(self, row: dict) -> dict:
        row["verified"] = self.is_verified(row)
        row["https"] = None if row["https"] is None else bool(row["https"])
        row["sponsored"] = bool(row["sponsored"])
        row["pricing_seen"] = bool(row["pricing_seen"])
        return row

    @staticmethod
    def is_verified(row: dict, now: datetime | None = None) -> bool:
        if row.get("health_status") != "up" or row.get("licence_status") != "reviewed_ok":
            return False
        try:
            checked = datetime.fromisoformat(str(row["health_checked_at"]).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return False
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=timezone.utc)
        return (now or datetime.now(timezone.utc)) - checked <= timedelta(days=HEALTH_FRESH_DAYS)

    def get(self, eid: str) -> dict | None:
        row = self.db._one("SELECT * FROM api_catalogue WHERE id = ?", (eid,))
        return self._decorate(row) if row else None

    def search(self, q: str = "", category: str = "", auth: str | None = None, verified_only: bool = False,
               include_sponsored: bool = False, limit: int = 200) -> list[dict]:
        sql, args = "SELECT * FROM api_catalogue WHERE 1=1", []
        if q:
            sql += " AND (name LIKE ? OR description LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        if category:
            sql += " AND category = ?"
            args.append(category)
        if auth is not None:
            sql += " AND auth = ?"
            args.append(auth)
        if not include_sponsored:
            sql += " AND sponsored = 0"
        sql += " ORDER BY category, name LIMIT ?"
        args.append(max(1, min(limit, 2000)) if not verified_only else 5000)
        rows = [self._decorate(r) for r in self.db._all(sql, tuple(args))]
        return [r for r in rows if r["verified"]][:limit] if verified_only else rows

    def categories(self) -> list[dict]:
        return self.db._all("SELECT category, COUNT(*) AS entries, SUM(health_status = 'up') AS up, "
                            "SUM(licence_status = 'reviewed_ok') AS reviewed_ok FROM api_catalogue "
                            "WHERE sponsored = 0 GROUP BY category ORDER BY category")

    def summary(self) -> dict:
        r = self.db._one("SELECT COUNT(*) AS entries, SUM(health_status != 'unchecked') AS health_checked, "
                         "SUM(health_status = 'up') AS up, SUM(licence_status = 'needs_review') AS needs_review, "
                         "SUM(licence_status = 'reviewed_ok') AS reviewed_ok FROM api_catalogue") or {}
        r = {k: (v or 0) for k, v in r.items()}
        r["verified"] = sum(1 for x in self.db._all(
            "SELECT * FROM api_catalogue WHERE health_status = 'up' AND licence_status = 'reviewed_ok'")
            if self.is_verified(x))
        r["notice"] = ("A listing is never proof that an API is safe, free or commercially usable. Entries stay "
                       "unverified until their docs answer and a person reviews their terms.")
        return r

    # ---- checks -------------------------------------------------------------------------------------
    def check(self, eid: str) -> dict:
        row = self.db._one("SELECT * FROM api_catalogue WHERE id = ?", (eid,))
        if not row:
            raise KeyError(eid)
        status, final_url, html = self.fetch(row["url"])
        health = "blocked" if status == -1 else ("up" if 200 <= status < 400 else "down")
        terms, pricing = scan_terms(final_url, html) if health == "up" else (None, False)
        lic = row["licence_status"]
        if lic not in REVIEW_STATUSES and health == "up":
            lic = "needs_review" if terms else "unknown"
        with self.db.connect() as conn:
            conn.execute("UPDATE api_catalogue SET health_status = ?, http_code = ?, health_checked_at = ?, "
                         "licence_status = ?, terms_url = COALESCE(?, terms_url), pricing_seen = ? WHERE id = ?",
                         (health, status if status > 0 else None, now_iso(), lic, terms, int(pricing), eid))
        return self.get(eid)

    def check_many(self, ids: list[str] | None = None, category: str = "", limit: int = 50,
                   workers: int = 6) -> dict:
        if not ids:
            sql, args = "SELECT id FROM api_catalogue WHERE sponsored = 0", []
            if category:
                sql += " AND category = ?"
                args.append(category)
            sql += " ORDER BY health_checked_at IS NOT NULL, health_checked_at LIMIT ?"
            args.append(max(1, min(limit, 200)))
            ids = [r["id"] for r in self.db._all(sql, tuple(args))]
        ids = ids[:200]
        with ThreadPoolExecutor(max_workers=max(1, min(workers, 8))) as ex:
            results = list(ex.map(self.check, ids))
        counts: dict[str, int] = {}
        for r in results:
            counts[r["health_status"]] = counts.get(r["health_status"], 0) + 1
        self.db.log_activity("catalogue.health", f"Checked {len(results)} API docs pages: {counts}", agent_id="security")
        return {"checked": len(results), "health": counts}

    def review_terms(self, eid: str, reviewer: str, status: str, note: str = "", terms_url: str | None = None) -> dict:
        if _is_agent(reviewer):
            raise PermissionError("a named person must review terms and licences, not AURA or an agent")
        if status not in REVIEW_STATUSES:
            raise ValueError(f"status must be one of {sorted(REVIEW_STATUSES)}")
        row = self.db._one("SELECT * FROM api_catalogue WHERE id = ?", (eid,))
        if not row:
            raise KeyError(eid)
        if status == "reviewed_ok" and not (terms_url or row["terms_url"]):
            raise ValueError("record the terms or licence page you read before marking it OK")
        with self.db.connect() as conn:
            conn.execute("UPDATE api_catalogue SET licence_status = ?, licence_note = ?, terms_url = COALESCE(?, terms_url), "
                         "licence_reviewed_by = ?, licence_reviewed_at = ? WHERE id = ?",
                         (status, note[:1000], terms_url, reviewer.strip()[:100], now_iso(), eid))
        self.db.log_activity("catalogue.review", f"{reviewer} marked {row['name']} terms: {status}", agent_id="security")
        return self.get(eid)
