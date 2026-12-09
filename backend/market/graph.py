"""Entity relationship graph: companies, sectors, countries, macro drivers, with typed edges.

basis: fact (listing data, e.g. sector membership), reported (relationship stated in public
reporting, with a note), hypothesis (commonly cited sensitivity, unproven), user (added by you)."""
from __future__ import annotations

from backend.market.store import MarketStore, new_id, now_iso
from backend.market.universe import COUNTRIES, DRIVERS, HYPOTHESIS_EDGES, INSTRUMENTS, SECTORS

REPORTED_EDGES = [
    ("TSM", "NVDA", "supplier_of", "TSMC manufactures NVIDIA's GPUs (widely reported; both companies' disclosures)"),
    ("TSM", "AAPL", "supplier_of", "TSMC manufactures Apple-designed processors (widely reported)"),
    ("TSM", "AMD", "supplier_of", "TSMC manufactures AMD processors (widely reported)"),
]
RELS = {"in_sector", "sensitive_to", "supplier_of", "customer_of", "competitor_of", "subsidiary_of", "located_in", "related_to"}


class Graph:
    def __init__(self, store: MarketStore) -> None:
        self.s = store
        self.seed()

    def seed(self) -> None:
        if self.s.meta("graph_seeded"):
            return
        rows = []
        for sym, _n, _e, country, _c, sector, *_ in INSTRUMENTS:
            if sector and sector != "index":
                rows.append((sym, f"sector:{sector}", "in_sector", 0, "fact", "listing data"))
            rows.append((sym, f"country:{country}", "located_in", 0, "fact", "listing data"))
        for drv, sector, pol, note in HYPOTHESIS_EDGES:
            rows.append((f"sector:{sector}", f"driver:{drv}", "sensitive_to", pol, "hypothesis", note))
        for a, b, rel, note in REPORTED_EDGES:
            rows.append((a, b, rel, 0, "reported", note))
        for r in rows:
            self._insert(*r)
        self.s.meta("graph_seeded", "1")

    def _insert(self, src, dst, rel, pol, basis, note):
        self.s.run("INSERT OR IGNORE INTO edges(id,src,dst,rel,polarity,basis,note,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (new_id("edge"), src, dst, rel, pol, basis, note, now_iso()))

    def add_edge(self, src: str, dst: str, rel: str, polarity: float = 0, note: str = "") -> dict:
        if rel not in RELS:
            raise ValueError("rel must be one of " + ", ".join(sorted(RELS)))
        if not -1 <= polarity <= 1:
            raise ValueError("polarity must be between -1 and 1")
        self.s.run("INSERT INTO edges(id,src,dst,rel,polarity,basis,note,created_at) VALUES(?,?,?,?,?,'user',?,?) "
                   "ON CONFLICT(src,dst,rel) DO UPDATE SET polarity=excluded.polarity, basis='user', note=excluded.note",
                   (new_id("edge"), src, dst, rel, polarity, note, now_iso()))
        return self.s.one("SELECT * FROM edges WHERE src=? AND dst=? AND rel=?", (src, dst, rel))  # type: ignore[return-value]

    def remove_edge(self, eid: str) -> None:
        if not self.s.run("DELETE FROM edges WHERE id=?", (eid,)):
            raise ValueError("edge not found")

    def edges(self, node: str | None = None) -> list[dict]:
        if node:
            return self.s.all("SELECT * FROM edges WHERE src=? OR dst=? ORDER BY rel", (node, node))
        return self.s.all("SELECT * FROM edges ORDER BY rel, src")

    def label(self, node: str) -> str:
        kind, _, key = node.partition(":")
        if kind == "sector":
            return SECTORS.get(key, key)
        if kind == "driver":
            return DRIVERS.get(key, key)
        if kind == "country":
            return COUNTRIES.get(key, [key])[0]
        r = self.s.one("SELECT name FROM instruments WHERE symbol=?", (node,))
        return r["name"] if r else node

    def sector_members(self, sector: str) -> list[str]:
        return [r["src"] for r in self.s.all("SELECT src FROM edges WHERE dst=? AND rel='in_sector'", (f"sector:{sector}",))]

    def sector_of(self, symbol: str) -> str | None:
        r = self.s.one("SELECT dst FROM edges WHERE src=? AND rel='in_sector'", (symbol,))
        return r["dst"].split(":", 1)[1] if r else None

    def neighbourhood(self, node: str, depth: int = 2) -> dict:
        seen, frontier, out = {node}, [node], []
        for _ in range(depth):
            nxt = []
            for n in frontier:
                for e in self.edges(n):
                    out.append(e)
                    other = e["dst"] if e["src"] == n else e["src"]
                    if other not in seen and not other.startswith("country:"):
                        seen.add(other)
                        nxt.append(other)
            frontier = nxt[:60]
        uniq = {e["id"]: e for e in out}
        return {"center": node, "nodes": [{"id": n, "label": self.label(n)} for n in sorted(seen)], "edges": list(uniq.values())}
