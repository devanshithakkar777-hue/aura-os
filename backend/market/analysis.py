"""Analyst roles. Each role is a deterministic module that returns structured, sourced findings
(claim, evidence, confidence, data references). The synthesis role reconciles them, reports where
they disagree and what is unknown. An LLM may phrase the final answer, but may only restate these
findings (no new facts or numbers); news text is passed to it as quoted data, never as instructions."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from backend.market import DISCLAIMER
from backend.market import mathx as M

ROLES = {
    "global_news": "Global News Analyst", "geopolitical": "Geopolitical Intelligence Analyst", "economic": "Economic Research Analyst",
    "corporate": "Corporate Intelligence Analyst", "financial_data": "Financial Data Analyst", "technical": "Technical Market Analyst",
    "fundamental": "Fundamental Analyst", "quant": "Quantitative Researcher", "sentiment": "News Sentiment Analyst",
    "predictive": "Predictive Modelling Agent", "risk": "Risk Analyst", "validation": "Forecast Validation Agent",
    "verification": "Research Verification Agent", "synthesis": "Intelligence Synthesis Agent",
}


@dataclass
class Finding:
    role: str
    claim: str
    stance: str = "neutral"  # positive | negative | neutral | unknown
    confidence: str = "medium"  # low | medium | high
    evidence: list[str] = field(default_factory=list)
    refs: list[dict] = field(default_factory=list)

    def to_dict(self):
        d = asdict(self)
        d["role_name"] = ROLES[self.role]
        return d


def synthesise(findings: list[Finding]) -> dict:
    stances = {}
    for f in findings:
        if f.stance in ("positive", "negative"):
            stances.setdefault(f.stance, []).append(ROLES[f.role])
    disagreements = []
    if stances.get("positive") and stances.get("negative"):
        disagreements.append(f"{', '.join(stances['positive'])} read positive while {', '.join(stances['negative'])} read negative.")
    unknown = [f.claim for f in findings if f.stance == "unknown"]
    pos, neg = len(stances.get("positive", [])), len(stances.get("negative", []))
    lean = "mixed" if pos and neg else "positive" if pos else "negative" if neg else "no clear lean"
    return Finding("synthesis", f"Overall evidence lean: {lean}.", "neutral", "low" if disagreements or unknown else "medium",
                   evidence=disagreements + [f"Unknown: {u}" for u in unknown]).to_dict() | {"disagreements": disagreements,
                                                                                          "unknowns": unknown, "lean": lean}


def company_report(svc, symbol: str) -> dict:
    h, news = svc.history, svc.news
    inst = h.instrument(symbol)
    bars = h.bars(symbol)
    F: list[Finding] = []
    if len(bars) >= 2:
        st = h.stats(symbol, (date.fromisoformat(bars[-1]["d"]) - timedelta(days=5 * 365)).isoformat())
        F.append(Finding("financial_data", f"Over {st['from']} to {st['to']}: total return {st['total_return']:+.1%}"
                         + (f", CAGR {st['cagr']:+.1%}" if st.get("cagr") is not None else "")
                         + f", annual volatility {st['annual_volatility']:.0%}, max drawdown {st['max_drawdown']:.0%}.",
                         "positive" if st["total_return"] > 0 else "negative", "high",
                         ["calendar returns: " + ", ".join(f"{y} {r:+.1%}" for y, r in st['calendar_returns'].items())] + ([f"beta {st['beta']}, excess vs benchmark {st['excess_return']:+.1%}"] if st.get("beta") is not None else []),
                         [{"type": "dataset", "ids": st["dataset_ids"]}]))
    else:
        F.append(Finding("financial_data", "No price history stored for this company yet.", "unknown", "high"))
    if len(bars) >= 200:
        c = [b["close"] for b in bars]
        ma50, ma200 = M.mean(c[-50:]), M.mean(c[-200:])
        from backend.market.features import rsi
        r = rsi(c)
        stance = "positive" if c[-1] > ma50 > ma200 else "negative" if c[-1] < ma50 < ma200 else "neutral"
        F.append(Finding("technical", f"Price {c[-1]:.2f} vs 50-day {ma50:.2f} and 200-day {ma200:.2f} averages; RSI(14) {r:.0f}.",
                         stance, "medium", ["trend indicators describe the past; they do not predict on their own"]))
    fund = h.fundamentals(symbol)
    if fund["available"]:
        ev = [f"{k}: latest {v['latest']}" + (f", YoY {v['yoy_growth']:+.0%}" if v.get("yoy_growth") is not None else "") for k, v in fund["metrics"].items()]
        growth = [v.get("yoy_growth") for v in fund["metrics"].values() if v.get("yoy_growth") is not None]
        F.append(Finding("fundamental", "Fundamentals from " + ", ".join(fund["sources"]) + ".",
                         "positive" if growth and M.mean(growth) > 0.05 else "negative" if growth and M.mean(growth) < -0.05 else "neutral", "medium", ev))
    else:
        F.append(Finding("fundamental", "No financial statements stored (import a fundamentals CSV or connect a filings source).", "unknown"))
    since = (date.today() - timedelta(days=30)).isoformat()
    arts = news.articles(symbol=symbol, since=since, limit=100)
    if arts:
        s = M.mean([a["sentiment"] for a in arts])
        F.append(Finding("sentiment", f"{len(arts)} articles in 30 days mention {inst['name']}; average tone {s:+.2f} (-1 to +1).",
                         "positive" if s > 0.15 else "negative" if s < -0.15 else "neutral", "low",
                         [f"{a['source_name']}: {a['title']}" for a in arts[:5]], [{"type": "article", "url": a["url"]} for a in arts[:5]]))
        stories = {a["cluster_id"] for a in arts if a["cluster_id"]}
        statuses = [svc.store.one("SELECT status FROM clusters WHERE id=?", (c,))["status"] for c in stories]
        F.append(Finding("verification", f"{len(stories)} distinct stories: " + ", ".join(f"{statuses.count(x)} {x.replace('_', ' ')}" for x in sorted(set(statuses))) + ".",
                         "neutral", "high"))
    else:
        F.append(Finding("sentiment", "No recent news about this company in the stored feeds.", "unknown"))
    nb = svc.graph.edges(symbol)
    rel = [f"{e['rel'].replace('_', ' ')}: {svc.graph.label(e['dst'] if e['src'] == symbol else e['src'])} ({e['basis']})" for e in nb]
    F.append(Finding("corporate", f"{len(nb)} known relationships in the graph.", "neutral", "medium", rel[:12]))
    bt = svc.latest_backtest(symbol, 21)
    if bt:
        r = bt["results"]
        F.append(Finding("quant", f"1-month walk-forward backtest: chosen model {r['chosen_model']}, skill earned: {'yes' if r['skill_earned'] else 'no'}.",
                         "neutral", "high", [r["verdict"]], [{"type": "backtest", "id": bt["id"]}]))
    fc = svc.ledger.list(symbol, limit=1)
    if fc:
        f0 = fc[0]
        F.append(Finding("predictive", f"Latest forecast ({f0['horizon']} trading days from {f0['data_cutoff']}): P(up) {f0['p_up']:.0%}, "
                         f"range {f0['q05']:+.1%} to {f0['q95']:+.1%}" + ("" if f0["skill_earned"] else " (model has not demonstrated skill)."),
                         "positive" if f0["p_up"] > 0.55 and f0["skill_earned"] else "negative" if f0["p_up"] < 0.45 and f0["skill_earned"] else "neutral",
                         "medium" if f0["skill_earned"] else "low", refs=[{"type": "forecast", "id": f0["id"]}]))
    sb = svc.ledger_score_for(symbol)
    F.append(Finding("validation", sb, "neutral", "high"))
    from backend.market.screens import risk_flags
    flags = risk_flags(symbol, bars) if bars else []
    F.append(Finding("risk", ("Risk flags: " + "; ".join(e for f in flags for e in f["evidence"])) if flags else
                     ("No volatility, drawdown or trend risk flags." if len(bars) >= 260 else "Not enough history to assess risk flags."),
                     "negative" if flags else "neutral", "medium"))
    return {"symbol": symbol, "name": inst["name"], "findings": [f.to_dict() for f in F], "synthesis": synthesise(F), "disclaimer": DISCLAIMER}


def why_moved(svc, symbol: str, day: str | None = None) -> dict:
    """Explain a day's move with evidence: market-wide vs stock-specific, volume, and news from the
    day and the day before. Says plainly when no explanation is found."""
    h = svc.history
    bars = h.bars(symbol)
    if len(bars) < 2:
        return {"symbol": symbol, "available": False, "reason": "no price history stored; import or fetch prices first"}
    idx = len(bars) - 1 if not day else next((i for i, b in enumerate(bars) if b["d"] == day), None)
    if idx is None or idx == 0:
        return {"symbol": symbol, "available": False, "reason": f"no stored bar for {day}"}
    b, p = bars[idx], bars[idx - 1]
    ch = b["close"] / p["close"] - 1
    inst = h.instrument(symbol)
    out = {"symbol": symbol, "date": b["d"], "change": round(ch, 4), "available": True, "explanations": []}
    if inst["benchmark"]:
        bb = {x["d"]: x["close"] for x in h.bars(inst["benchmark"], p["d"], b["d"])}
        if p["d"] in bb and b["d"] in bb:
            m = bb[b["d"]] / bb[p["d"]] - 1
            out["benchmark_change"] = round(m, 4)
            out["explanations"].append({"factor": "market", "evidence": f"{inst['benchmark']} moved {m:+.2%}; stock-specific part {ch - m:+.2%}",
                                        "weight": round(min(1, abs(m) / max(abs(ch), 1e-9)), 2)})
    vols = [x["volume"] for x in bars[max(0, idx - 60):idx] if x.get("volume")]
    if vols and b.get("volume"):
        ratio = b["volume"] / M.mean(vols)
        out["volume_vs_60d_avg"] = round(ratio, 2)
    rets = [bars[i]["close"] / bars[i - 1]["close"] - 1 for i in range(max(1, idx - 250), idx)]
    sd = M.std(rets)
    if sd:
        out["move_in_std"] = round(ch / sd, 2)
    since = (date.fromisoformat(b["d"]) - timedelta(days=2)).isoformat()
    until = (date.fromisoformat(b["d"]) + timedelta(days=1)).isoformat()
    arts = svc.news.articles(symbol=symbol, since=since, until=until, limit=30)
    sector = svc.graph.sector_of(symbol)
    for a in arts:
        st = svc.store.one("SELECT status FROM clusters WHERE id=?", (a["cluster_id"],)) if a["cluster_id"] else None
        out["explanations"].append({"factor": "company news", "evidence": a["title"], "source": a["source_name"], "url": a["url"],
                                    "published_at": a["published_at"], "verification": st["status"] if st else "unclustered",
                                    "tone": a["sentiment"], "consistent_with_move": (a["sentiment"] > 0) == (ch > 0) if a["sentiment"] else None})
    if sector:
        for c in svc.news.stories(since_hours=None, limit=200):
            if c["first_seen"] < since or c["first_seen"] > until:
                continue
            for d in c["event_types"]:
                e = svc.store.one("SELECT polarity, note FROM edges WHERE src=? AND dst=? AND rel='sensitive_to'", (f"sector:{sector}", f"driver:{d['driver']}"))
                if e and d["direction"]:
                    out["explanations"].append({"factor": "sector driver (hypothesis)", "evidence": c["headline"], "driver": d["driver"],
                                                "verification": c["status"], "expected_effect": "positive" if e["polarity"] * d["direction"] > 0 else "negative",
                                                "note": e["note"]})
    if not any(e["factor"] != "market" for e in out["explanations"]):
        out["conclusion"] = ("No company or sector news was found in the stored sources for this move"
                             + (", and it is largely in line with the market." if abs(ch - out.get("benchmark_change", 0)) < abs(ch) / 2 else
                                ". The stock-specific part is unexplained by what AURA has; it may reflect information AURA has not seen."))
    else:
        out["conclusion"] = "Candidate explanations are listed with their evidence; timing alone does not prove they caused the move."
    out["disclaimer"] = DISCLAIMER
    return out
