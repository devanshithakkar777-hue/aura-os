"""Market questions as AURA missions (and quick chat answers).

Flow for a market mission: (1) `market.gather` routes the question to the right analysts and
writes numbered, sourced findings [F1..Fn] to the mission folder; (2) a draft step answers using
only those findings; (3) `market.audit` rejects any number or citation that is not in the
findings and writes the audited report with sources and the disclaimer. The model never supplies
a market fact on its own.

`classify(text)` and `quick_answer(text)` let chat answer simple market questions directly from
the same findings, without a model."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.market import DISCLAIMER

SERVICE = None  # set by build_container; tests set it directly

INTENTS = [
    ("why_moved", re.compile(r"\bwhy (did|has|is)\b.*\b(rise|rose|risen|fall|fell|fallen|drop|dropped|jump|jumped|surge|surged|crash|crashed|move|moved|up|down)\b", re.I)),
    ("forecast", re.compile(r"\b(forecast|predict|prediction|will .* (rise|fall|go up|go down)|price target|probability)\b", re.I)),
    ("rally_patterns", re.compile(r"\b(pattern|similar)\b.*\brall(y|ies)\b", re.I)),
    ("fundamentals_lag", re.compile(r"\bimproving fundamentals\b|\bfundamentals?\b.*\b(not|haven'?t|yet)\b.*\bprice\b", re.I)),
    ("sector_outlook", re.compile(r"\bsectors?\b.*\b(grow|growth|outlook|next|benefit|outperform)\b", re.I)),
    ("beneficiaries", re.compile(r"\b(which|what) (companies|stocks|firms)\b.*\b(benefit|gain|affected|hurt|exposed)\b", re.I)),
    ("company_analysis", re.compile(r"\b(analy[sz]e|analysis|performance|deep dive|research)\b", re.I)),
    ("world_today", re.compile(r"\b(today|this week|latest|overnight|right now|happened)\b.*\b(market|stocks?|sensex|nifty|economy|shares)\b|\bmarket (brief|briefing|summary|news)\b", re.I)),
]
# Plain "market" is not enough ("go-to-market plan", "market research for BizIQ" are not stock questions).
MARKET_WORDS = re.compile(r"\b(stocks?|shares?|share market|stock market|markets|sensex|nifty|nse|bse|nasdaq|nyse|equity|equities|"
                          r"rall(y|ies)|fundamentals|earnings|ipo|market (brief|briefing|summary|news)|"
                          r"(indian|global|world|us) market)\b", re.I)
HORIZON_WORDS = [("12m", r"\b(12 months|one year|1 year|a year|12-month)\b"), ("6m", r"\b(6 months|six months)\b"),
                 ("3m", r"\b(3 months|three months|quarter)\b"), ("1m", r"\b(1 month|one month|a month|30 days)\b"),
                 ("5d", r"\b(week|5 days|five days)\b"), ("1d", r"\b(tomorrow|next day|1 day)\b")]
THEMES = {"ai_adoption": r"\b(ai|artificial intelligence|generative|llm)\b", "crude_oil": r"\b(oil|crude)\b",
          "semiconductor_supply": r"\b(chip|semiconductor)s?\b", "interest_rates_in": r"\b(rate cut|rate hike|repo|rbi)\b",
          "defence_spending": r"\bdefen[cs]e\b", "infra_capex": r"\binfrastructure\b", "monsoon": r"\bmonsoon\b",
          "trade_tariffs": r"\btariffs?\b", "inr_usd": r"\brupee\b"}


def classify(text: str) -> str | None:
    """Intent of a market question, or None if it is not one."""
    from backend.market.newsproc import extract_entities
    syms = extract_entities(text)[1]
    if not MARKET_WORDS.search(text) and not syms:
        return None
    for name, rx in INTENTS:
        if rx.search(text):
            if name == "company_analysis" and not syms:
                continue
            return name
    return "company_analysis" if syms else "world_today"


@dataclass
class Findings:
    intent: str
    question: str
    items: list[dict] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)

    def add(self, text: str, refs: list[dict] | None = None) -> str:
        fid = f"F{len(self.items) + 1}"
        self.items.append({"id": fid, "text": text, "refs": refs or []})
        for r in refs or []:
            if r.get("url") and r not in self.sources:
                self.sources.append(r)
        return fid

    def brief(self, limit: int = 2900) -> str:
        lines = [f"Market findings for: {self.question} (intent: {self.intent})"]
        lines += [f"[{i['id']}] {i['text']}" for i in self.items]
        if self.unknowns:
            lines.append("Unknown / not available: " + "; ".join(self.unknowns))
        out = "\n".join(lines)
        return out if len(out) <= limit else out[:limit - 40] + "\n[... more findings in market/findings.json]"

    def to_dict(self) -> dict:
        return {"intent": self.intent, "question": self.question, "findings": self.items, "unknowns": self.unknowns,
                "sources": self.sources, "disclaimer": DISCLAIMER}


def _syms(text: str) -> list[str]:
    from backend.market.newsproc import extract_entities
    return [s for s in extract_entities(text)[1] if s not in ("NIFTY50", "SENSEX", "SPX")]


def gather(svc, question: str, refresh: bool = True) -> Findings:
    intent = classify(question) or "world_today"
    F = Findings(intent, question)
    syms = _syms(question)
    if refresh and intent in ("world_today", "beneficiaries", "why_moved", "sector_outlook"):
        rep = svc.news.refresh()
        bad = [f["name"] for f in rep["feeds"] if f["status"] != "ok"]
        if bad:
            F.unknowns.append(f"{len(bad)} of {len(rep['feeds'])} news sources could not be reached ({', '.join(bad[:4])})")
    india_focus = bool(re.search(r"\b(india|indian|nse|bse|sensex|nifty|rbi|sebi)\b", question, re.I))
    if intent == "world_today":
        stories = [s for s in svc.news.stories(since_hours=24, min_relevance=0.5, limit=40) if s["status"] != "opinion"]
        india = [s for s in stories if "IN" in {e["id"] for e in s["entities"] if e["type"] == "country"} or s["symbols"]]
        for s in (india + [s for s in stories if s not in india])[:8]:
            art = svc.news.story(s["id"])["articles"][0]
            F.add(f"{s['headline']} ({s['status'].replace('_', ' ')}, {s['n_owners']} independent source(s), first seen {s['first_seen'][:16]})",
                  [{"url": art["url"], "source": art["source_name"]}])
            if s["event_types"] or s["symbols"]:
                imp = svc.impact.analyse(svc.news.story(s["id"]))
                ok = (lambda sym: (svc.store.one("SELECT country FROM instruments WHERE symbol=?", (sym,)) or {}).get("country") == "IN") \
                    if india_focus else (lambda sym: True)
                b = ", ".join([x["symbol"] for x in imp["beneficiaries"] if ok(x["symbol"])][:4])
                n = ", ".join([x["symbol"] for x in imp["negatively_affected"] if ok(x["symbol"])][:4])
                if b or n:
                    F.add(f"Possible market link for that story (sector sensitivities, unproven): may help {b or 'none identified'}; "
                          f"may weigh on {n or 'none identified'}.")
        if not stories:
            F.unknowns.append("no market-relevant stories in the last 24 hours from the reachable sources")
    elif intent in ("company_analysis", "forecast", "why_moved") and not syms:
        F.unknowns.append("no listed company recognised in the question; name it (e.g. TCS, Infosys, HDFC Bank)")
    elif intent == "company_analysis":
        for s in syms[:2]:
            r = svc.company(s)
            for f in r["findings"]:
                refs = [x for x in f.get("refs", []) if x.get("url")]
                F.add(f"{r['name']} / {f['role_name']}: {f['claim']}" + (f" Evidence: {'; '.join(f['evidence'][:3])}" if f["evidence"] else ""),
                      [{"url": x["url"], "source": "article"} for x in refs])
            syn = r["synthesis"]
            F.add(f"{r['name']} synthesis: {syn['claim']}" + (f" Disagreements: {' '.join(syn['disagreements'])}" if syn["disagreements"] else ""))
            F.unknowns += [u for u in syn["unknowns"]][:3]
    elif intent == "why_moved":
        w = svc.why(syms[0])
        if not w["available"]:
            F.unknowns.append(w["reason"])
        else:
            F.add(f"{syms[0]} closed {w['change']:+.2%} on {w['date']}" + (f"; benchmark {w['benchmark_change']:+.2%}" if "benchmark_change" in w else "")
                  + (f"; volume {w['volume_vs_60d_avg']}x its 60-day average" if w.get("volume_vs_60d_avg") else "") + ".")
            for e in w["explanations"]:
                if e["factor"] != "market":
                    F.add(f"{e['factor']}: {e['evidence']} ({e.get('verification', '')})", [{"url": e["url"], "source": e.get("source")}] if e.get("url") else [])
            F.add(w["conclusion"])
    elif intent == "forecast":
        h = next((k for k, rx in HORIZON_WORDS if re.search(rx, question, re.I)), "1m")
        from backend.market.features import HORIZONS
        f = svc.forecast(syms[0], HORIZONS[h])
        if not f.get("available", True):
            F.unknowns.append(f["reason"])
        else:
            F.add(f"{f['label']}: {syms[0]} over {h} from {f['data_cutoff']}: P(rise) {f['p_up']:.0%}, expected {f['exp_return']:+.1%}, "
                  f"90% range {f['q05']:+.1%} to {f['q95']:+.1%} (prices {f['price_range']['low_5pct']} to {f['price_range']['high_95pct']}). "
                  f"Ledger id {f['id']}.")
            F.add("Backtest verdict: " + str(f["evidence"]["backtest"]["verdict"]))
            F.add("Could push it up: " + "; ".join(f["what_could_drive_it_up"][:3]) + ". Could push it down: " + "; ".join(f["what_could_drive_it_down"][:3]) + ".")
            F.add("Forecast track record: " + svc.ledger_score_for(syms[0]))
    elif intent == "sector_outlook":
        o = svc.sector_outlook()
        for r in o["sectors"][:8]:
            F.add(f"{r['label']}: news score {r['news_score']:+.2f}" + (f", 6-month median return {r['momentum_6m_median']:+.1%}" if "momentum_6m_median" in r else "")
                  + (f", {r['breadth_above_200d']:.0%} of members above 200-day average" if "breadth_above_200d" in r else "")
                  + (f". Drivers: {'; '.join(r['drivers'][:2])}" if r["drivers"] else ""))
        F.unknowns.append(o["limits"])
    elif intent == "beneficiaries":
        theme = next((d for d, rx in THEMES.items() if re.search(rx, question, re.I)), None)
        if not theme:
            F.unknowns.append("could not tell which development the question is about")
        else:
            for e in svc.store.all("SELECT * FROM edges WHERE dst=? AND rel='sensitive_to' ORDER BY polarity DESC", (f"driver:{theme}",)):
                sec = e["src"].split(":", 1)[1]
                mem = svc.graph.sector_members(sec)
                lean = "benefit" if e["polarity"] > 0 else "be hurt" if e["polarity"] < 0 else "be affected either way"
                F.add(f"{svc.graph.label(e['src'])} could {lean} ({e['note']}; hypothesis). Stored companies: {', '.join(mem) or 'none'}.")
            for s in svc.news.stories(since_hours=24 * 14, limit=200):
                if any(d["driver"] == theme for d in s["event_types"]) and s["status"] in ("verified_official", "corroborated"):
                    art = svc.news.story(s["id"])["articles"][0]
                    F.add(f"Recent verified development: {s['headline']}", [{"url": art["url"], "source": art["source_name"]}])
                    if len(F.items) > 14:
                        break
    elif intent == "rally_patterns":
        r = svc.history.rally_screen()
        if not r["available"]:
            F.unknowns.append(r["reason"])
        else:
            F.add("Most similar to pre-rally paths: " + ", ".join(f"{x['symbol']} ({x['similarity_to_pre_rally_paths']})" for x in r["results"][:8]))
            F.add(f"Historical lift of this pattern: {r['historical_lift']}. {r['caveat']}")
    elif intent == "fundamentals_lag":
        op = [f for f in svc.opportunities()["findings"] if f["kind"] == "fundamentals_ahead_of_price"]
        for f in op[:8]:
            F.add(f"{f['symbol']}: " + "; ".join(f["evidence"]) + f" (evidence {f['evidence_quality']}). {f['uncertainty']}")
        if not op:
            F.unknowns.append("no stored company currently shows improving fundamentals with a lagging price "
                              "(or fundamentals have not been imported)")
    return F


DRAFT_INSTRUCTIONS = (
    "Answer the objective using ONLY the market findings from the previous step. Cite each statement with its finding id, "
    "like [F3]. Every number you write must appear in a cited finding; do not add prices, percentages, dates, companies or "
    "events from memory. Say clearly what is unknown. Separate verified facts from hypotheses and forecasts, and never call "
    "a forecast certain. No buy/sell recommendations. Keep it clear and concise.")

_NUM = re.compile(r"(?<![\w\[])[-+]?\d+(?:[.,]\d+)?%?")


def audit(draft: str, findings: dict) -> dict:
    ids = {f["id"] for f in findings["findings"]}
    cited = set(re.findall(r"\[(F\d+)\]", draft))
    bad_cites = sorted(cited - ids)
    corpus = " ".join(f["text"] for f in findings["findings"]) + " " + " ".join(findings.get("unknowns", []))
    known = {n.replace(",", "").lstrip("+") for n in _NUM.findall(corpus)}
    unsupported = []
    for n in _NUM.findall(re.sub(r"\[F\d+\]", "", draft)):
        k = n.replace(",", "").lstrip("+")
        if k.rstrip("%") in {"0", "1", "2", "3", "4", "5"} and "%" not in k:
            continue  # list numbering and small counts
        if k not in known and k.lstrip("-") not in known and k.rstrip("%") not in {x.rstrip("%") for x in known}:
            unsupported.append(n)
    passed = bool(cited) and not bad_cites and not unsupported
    return {"passed": passed, "cited": sorted(cited), "unknown_citations": bad_cites, "unsupported_numbers": sorted(set(unsupported)),
            "uncited": not cited}


def report(draft: str, findings: dict, result: dict) -> str:
    src = "\n".join(f"- [{s.get('source') or 'source'}]({s['url']})" for s in findings["sources"]) or "- (no external articles cited)"
    fl = "\n".join(f"- **{f['id']}** {f['text']}" for f in findings["findings"])
    return (f"{draft.strip()}\n\n---\n\n## Findings used\n\n{fl}\n\n## Sources\n\n{src}\n\n"
            f"## Audit\n\nCitations checked: {len(result['cited'])}; unsupported numbers: {len(result['unsupported_numbers'])}.\n\n"
            f"*{DISCLAIMER}*\n")


def quick_answer(text: str, refresh: bool = False) -> dict | None:
    """For chat: the findings themselves, no model. None if not a market question."""
    if SERVICE is None or not classify(text):
        return None
    F = gather(SERVICE, text, refresh=refresh)
    return F.to_dict() | {"text": F.brief(6000) + "\n\n" + DISCLAIMER}


def write(ws: Path, name: str, data) -> None:
    d = ws / "market"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def chat_answer(text: str, intent: str | None = None, conversation_id: str | None = None) -> str | None:
    """Chat hook (supervisor.register_intent): sourced findings as a readable reply, no model, no
    network refresh (uses what is stored; the background refresh or a mission fetches new news)."""
    if SERVICE is None:
        return None
    F = gather(SERVICE, text, refresh=False)
    lines = []
    for i in F.items[:12]:
        refs = " ".join(f"[{r.get('source') or 'source'}]({r['url']})" for r in i["refs"] if r.get("url"))
        lines.append(f"- {i['text']}" + (f" {refs}" if refs else ""))
    if not lines and not F.unknowns:
        return None
    out = ["Here is what AURA's market sources show (no AI-generated facts):", *lines]
    if F.unknowns:
        out.append("\nNot available: " + "; ".join(F.unknowns))
    stamp = SERVICE.store.meta("last_auto_refresh") or max((f["last_fetch"] or "" for f in SERVICE.news.feeds()), default="")
    out.append(f"\nNews last refreshed: {stamp[:16].replace('T', ' ') + ' UTC' if stamp else 'never (refresh news in Market, or start a mission)'}.")
    out.append("For a full written answer with an audit, say \"start a mission to\" followed by your question.")
    out.append(f"\n_{DISCLAIMER}_")
    return "\n".join(out)
