"""Event-to-market analysis: from a verified story to potentially affected sectors and companies,
with historical comparables measured on stored data (event study), current conditions,
scenarios and explicit uncertainties. Nothing is asserted without a source or a computation;
where data is missing the answer says "not available"."""
from __future__ import annotations

import re
from datetime import date, timedelta

from backend.market import mathx as M
from backend.market.graph import Graph
from backend.market.history import History
from backend.market.newsproc import NEG, POS
from backend.market.store import MarketStore

# driver: (trigger patterns, inherent direction or 0 = read direction from the sentence)
EVENT_RULES: dict[str, tuple[list[str], int]] = {
    "crude_oil": ([r"\bcrude\b", r"\boil price", r"\bbrent\b", r"\bopec\b"], 0),
    "interest_rates_in": ([r"\brepo rate\b", r"\brbi\b.*\b(rate|policy)\b", r"\bmonetary policy committee\b"], 0),
    "interest_rates_us": ([r"\bfed(eral reserve)?\b.*\brates?\b", r"\bfomc\b"], 0),
    "inr_usd": ([r"\brupee\b"], 0),
    "semiconductor_supply": ([r"\b(chip|semiconductor)s? (shortage|supply|disruption|export (curbs|controls|ban))", r"\bfab\b.*\b(fire|outage|shut)", r"\bchip shortage\b"], +1),
    "ai_adoption": ([r"\bartificial intelligence\b", r"\bgenerative ai\b", r"\bai (model|chips?|spending|investment|data cent(er|re)s?)\b", r"\bllm\b"], +1),
    "monsoon": ([r"\bmonsoon\b"], 0),
    "defence_spending": ([r"\bdefen[cs]e (budget|spending|order|contract|procurement)\b"], +1),
    "infra_capex": ([r"\binfrastructure (spending|capex|push|projects?)\b", r"\bcapital expenditure\b.*\bgovernment\b"], +1),
    "metal_prices": ([r"\b(steel|copper|aluminium|aluminum|iron ore) prices?\b"], 0),
    "us_tech_demand": ([r"\b(it|tech) spending\b", r"\bdeal wins?\b.*\bit\b", r"\benterprise demand\b"], 0),
    "pharma_regulation": ([r"\busfda\b", r"\bfda\b.*\b(warning letter|import alert|observations?)\b"], +1),
    "geopolitical_risk": ([r"\bwar\b", r"\bmissile", r"\bmilitary (strike|escalation)\b", r"\binvasion\b", r"\bconflict escalat"], +1),
    "trade_tariffs": ([r"\btariffs?\b", r"\bexport (curbs|controls|ban)\b", r"\btrade war\b"], +1),
}
UP_WORDS = POS | {"hike", "hikes", "raise", "raises", "raised", "higher", "spike", "spikes", "weakens", "depreciates", "above normal", "surplus"}
DOWN_WORDS = (NEG - {"war", "strike", "sanctions", "disruption", "shortage"}) | {"cut", "cuts", "lower", "eases", "strengthens", "appreciates", "below normal", "deficient"}
# rupee: "rupee weakens" means USD/INR up (driver is USD/INR)
INVERT_SENTENCE = {"inr_usd": {"weakens": 1, "falls": 1, "slumps": 1, "depreciates": 1, "record low": 1, "strengthens": -1,
                               "rises": -1, "gains": -1, "appreciates": -1}}


def _near_direction(low: str, pattern: str) -> int:
    """Direction words close to the trigger (3 words before, 4 after), so "oil prices surge as
    OPEC cuts output" reads as oil UP, not cancelled out by "cuts"."""
    mt = re.search(pattern, low)
    if not mt:
        return 0
    before = re.findall(r"[a-z]+", low[:mt.start()])[-3:]
    after = re.findall(r"[a-z]+", low[mt.end():])[:4]
    win = before + after
    pairs = {" ".join(win[i:i + 2]) for i in range(len(win) - 1)}
    up = sum(1 for w in win if w in UP_WORDS) + sum(1 for p in pairs if p in UP_WORDS)
    dn = sum(1 for w in win if w in DOWN_WORDS) + sum(1 for p in pairs if p in DOWN_WORDS)
    return 1 if up > dn else -1 if dn > up else 0


def detect_event_types(text: str) -> list[dict]:
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", text):
        low = sent.lower()
        for drv, (pats, inherent) in EVENT_RULES.items():
            m = next((p for p in pats if re.search(p, low)), None)
            if not m:
                continue
            direction = inherent
            if not direction:
                if drv in INVERT_SENTENCE:
                    hits = [v for k, v in INVERT_SENTENCE[drv].items() if k in low]
                    direction = hits[0] if hits else 0
                else:
                    direction = _near_direction(low, m)
            if not any(o["driver"] == drv for o in out):
                out.append({"driver": drv, "direction": direction, "matched": sent[:200]})
    return out


class ImpactAnalyzer:
    def __init__(self, store: MarketStore, graph: Graph, history: History) -> None:
        self.s, self.g, self.h = store, graph, history

    def analyse(self, story: dict) -> dict:
        drivers = story.get("event_types") or []
        named = story.get("symbols") or []
        scores: dict[str, dict] = {}

        def add(sym: str, score: float, why: str, basis: str):
            r = scores.setdefault(sym, {"symbol": sym, "name": self.g.label(sym), "score": 0.0, "paths": []})
            r["score"] += score
            r["paths"].append({"why": why, "basis": basis, "contribution": round(score, 3)})

        for sym in named:
            sent = story.get("sentiment", 0)
            add(sym, sent, f"named in the story (story tone {sent:+.2f})", "reported")
            for e in self.s.all("SELECT * FROM edges WHERE (src=? OR dst=?) AND rel IN ('supplier_of','customer_of')", (sym, sym)):
                other = e["dst"] if e["src"] == sym else e["src"]
                add(other, 0.5 * sent, f"{e['rel'].replace('_', ' ')} link with {sym}: {e['note']}", e["basis"])
        for d in drivers:
            if not d["direction"]:
                continue
            for e in self.s.all("SELECT * FROM edges WHERE dst=? AND rel='sensitive_to'", (f"driver:{d['driver']}",)):
                sector = e["src"].split(":", 1)[1]
                pol = d["direction"] * e["polarity"]
                if pol == 0:
                    continue
                for sym in self.g.sector_members(sector):
                    add(sym, 0.6 * pol, f"{self.g.label(e['dst'])} {'up' if d['direction'] > 0 else 'down'} -> "
                                        f"{self.g.label(e['src'])} ({e['note']})", e["basis"])
        affected = sorted(scores.values(), key=lambda r: -abs(r["score"]))
        for r in affected:
            r["score"] = round(r["score"], 3)
            r["lean"] = "potential beneficiary" if r["score"] >= 0.25 else "potentially hurt" if r["score"] <= -0.25 else "unclear"
            r["conditions"] = self._conditions(r["symbol"])
        comparables = self._comparables(story, [r["symbol"] for r in affected[:12]])
        unc = []
        if story.get("status") not in ("verified_official", "corroborated"):
            unc.append(f"The reporting is {story.get('status', 'unverified').replace('_', ' ')}: confirm it before acting on any of this.")
        if any(p["basis"] == "hypothesis" for r in affected for p in r["paths"]):
            unc.append("Sector links are commonly cited sensitivities (hypotheses), not measured effects on these companies.")
        if not comparables["events"]:
            unc.append("No comparable past events are stored yet, so there is no measured historical reaction.")
        if story.get("conflicts"):
            unc.append("Sources disagree: " + "; ".join(story["conflicts"]))
        if not drivers and not named:
            unc.append("No market driver or listed company was recognised in this story.")
        unc.append("Markets may already have priced the news in; correlation with past events does not establish cause.")
        return {
            "story": {k: story.get(k) for k in ("id", "headline", "status", "first_seen", "n_owners", "topics")},
            "event_types": drivers, "countries": [e for e in story.get("entities", []) if e["type"] == "country"],
            "beneficiaries": [r for r in affected if r["lean"] == "potential beneficiary"][:15],
            "negatively_affected": [r for r in affected if r["lean"] == "potentially hurt"][:15],
            "unclear": [r for r in affected if r["lean"] == "unclear"][:10],
            "historical_comparables": comparables, "scenarios": self._scenarios(drivers, affected), "uncertainties": unc,
        }

    def _conditions(self, sym: str) -> dict | None:
        b = self.h.bars(sym)
        if len(b) < 30:
            return None
        c = [r["close"] for r in b]
        rets = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
        v20 = M.std(rets[-20:]) * 252 ** 0.5
        v1y = M.std(rets[-252:]) * 252 ** 0.5
        return {"as_of": b[-1]["d"], "return_20d": round(c[-1] / c[-21] - 1, 4) if len(c) > 21 else None,
                "volatility_20d": round(v20, 4), "volatility_1y": round(v1y, 4), "vol_elevated": v20 > 1.3 * v1y}

    def _comparables(self, story: dict, symbols: list[str]) -> dict:
        drivers = {(d["driver"], d["direction"]) for d in story.get("event_types") or [] if d["direction"]}
        if not drivers or not symbols:
            return {"events": [], "reactions": []}
        cutoff = (date.fromisoformat(story["first_seen"][:10]) - timedelta(days=7)).isoformat()
        past = []
        for c in self.s.all("SELECT id, headline, first_seen, event_types, status FROM clusters WHERE first_seen < ? AND id != ? "
                            "ORDER BY first_seen DESC LIMIT 2000", (cutoff, story["id"])):
            if {(d["driver"], d["direction"]) for d in c["event_types"]} & drivers and c["status"] in ("verified_official", "corroborated"):
                past.append(c)
        reactions = []
        for sym in symbols:
            ar = [x for x in (self.event_return(sym, c["first_seen"][:10], 5) for c in past[:40]) if x is not None]
            if ar:
                reactions.append({"symbol": sym, "n_events": len(ar), "mean_abnormal_5d": round(M.mean(ar), 4),
                                  "share_positive": round(sum(1 for x in ar if x > 0) / len(ar), 2),
                                  "note": "abnormal = stock minus its benchmark, day before the event to 5 trading days after"})
        return {"events": [{"id": c["id"], "headline": c["headline"], "date": c["first_seen"][:10]} for c in past[:10]],
                "reactions": reactions}

    def event_return(self, sym: str, d: str, n: int) -> float | None:
        b = self.h.bars(sym, (date.fromisoformat(d) - timedelta(days=10)).isoformat(), (date.fromisoformat(d) + timedelta(days=n * 2 + 7)).isoformat())
        pre = [r for r in b if r["d"] < d]
        post = [r for r in b if r["d"] >= d]
        if not pre or len(post) < n:
            return None
        ret = post[n - 1]["close"] / pre[-1]["close"] - 1
        inst = self.s.one("SELECT benchmark FROM instruments WHERE symbol=?", (sym,))
        if inst and inst["benchmark"]:
            bb = {r["d"]: r["close"] for r in self.h.bars(inst["benchmark"], pre[-1]["d"], post[n - 1]["d"])}
            if pre[-1]["d"] in bb and post[n - 1]["d"] in bb:
                ret -= bb[post[n - 1]["d"]] / bb[pre[-1]["d"]] - 1
        return ret

    def _scenarios(self, drivers: list[dict], affected: list[dict]) -> list[dict]:
        if not affected:
            return []
        top_pos = [r["symbol"] for r in affected if r["score"] > 0][:3]
        top_neg = [r["symbol"] for r in affected if r["score"] < 0][:3]
        return [
            {"name": "As hypothesised", "description": "The development persists and the commonly cited sensitivities play out"
             + (f": relative strength in {', '.join(top_pos)}" if top_pos else "") + (f", pressure on {', '.join(top_neg)}" if top_neg else "") + "."},
            {"name": "Already priced in / transient", "description": "The market had anticipated the news or it reverses quickly; "
             "little lasting effect beyond a short-term move."},
            {"name": "Escalation or second-order effects", "description": "The development widens (more countries, longer duration, policy "
             "response) and effects spread to suppliers, customers and the broader index; downside risk rises for exposed names."},
        ]
