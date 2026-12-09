"""Deterministic news processing: topics, entities, sentiment, claim type, importance, market
relevance, duplicate detection and story clustering.

All rules are transparent keyword/lexicon rules so every label can be explained ("tagged
central_banks because the headline mentions 'repo rate'"). An LLM may later add summaries, but
labels and scores never depend on one. News text is treated as data only: nothing in an article
can trigger an action."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from backend.market.universe import COUNTRIES, INSTRUMENTS, SECTORS

TOPICS: dict[str, list[str]] = {
    "geopolitics": ["war", "military", "missile", "sanction", "ceasefire", "border", "nato", "conflict", "troops", "diplomat", "summit"],
    "india_politics": ["lok sabha", "rajya sabha", "parliament", "prime minister modi", "election commission", "union cabinet", "state election", "bjp", "congress party"],
    "central_banks": ["rbi", "reserve bank", "repo rate", "monetary policy", "federal reserve", "the fed", "fomc", "ecb", "rate cut", "rate hike", "central bank", "mpc"],
    "policy_regulation": ["sebi", "regulator", "regulation", "ministry", "policy", "notification", "circular", "budget", "gst", "pli scheme", "ban on", "antitrust", "sec "],
    "corporate": ["quarterly results", "q1", "q2", "q3", "q4", "earnings", "profit", "revenue", "dividend", "buyback", "board", "ceo", "guidance", "order win", "stake"],
    "technology_ai": ["artificial intelligence", " ai ", "ai model", "generative ai", "llm", "openai", "chatgpt", "data centre", "data center", "cloud", "gpu"],
    "semis_robotics": ["semiconductor", "chip", "chipmaker", "foundry", "wafer", "fab ", "robot", "robotics", "tsmc", "nvidia"],
    "energy_commodities": ["crude", "oil price", "brent", "opec", "natural gas", "lng", "coal", "gold price", "copper", "commodity", "commodities", "steel price"],
    "banking_markets": ["sensex", "nifty", "stock market", "shares", "equities", "bond yield", "rupee", "fii", "fpi", "ipo", "index", "bank"],
    "startups_vc_ma": ["startup", "funding round", "series a", "series b", "venture capital", "acquisition", "acquire", "merger", "unicorn", "valuation"],
    "employment": ["jobs", "layoff", "hiring", "unemployment", "payrolls", "workforce", "employment"],
    "science": ["research", "scientists", "study finds", "breakthrough", "discovery", "isro", "nasa", "vaccine"],
    "macro": ["inflation", "cpi", "wpi", "gdp", "iip", "pmi", "fiscal deficit", "current account", "recession", "growth forecast", "imf", "world bank"],
    "trade": ["tariff", "export", "import", "trade deal", "trade war", "wto", "free trade", "customs duty", "trade deficit"],
    "disasters": ["earthquake", "flood", "cyclone", "hurricane", "wildfire", "tsunami", "drought", "outage", "explosion", "pandemic"],
}

POS = {"surge", "surges", "soar", "soars", "jump", "jumps", "rally", "rallies", "gain", "gains", "beat", "beats", "record high",
       "upgrade", "upgrades", "growth", "profit rises", "strong", "boost", "boosts", "approval", "approves", "wins", "win",
       "expands", "rebound", "rebounds", "outperform", "higher", "rise", "rises", "climb", "climbs", "optimism", "recovery"}
NEG = {"plunge", "plunges", "crash", "crashes", "slump", "slumps", "fall", "falls", "drop", "drops", "miss", "misses",
       "downgrade", "downgrades", "loss", "losses", "weak", "cut", "cuts", "layoffs", "fraud", "probe", "penalty", "fine",
       "ban", "default", "bankruptcy", "recession", "lower", "decline", "declines", "slowdown", "warning", "sanctions",
       "strike", "war", "disruption", "shortage", "halt", "halts", "selloff", "sell-off", "tumble", "tumbles", "fear", "fears"}
NEGATORS = {"not", "no", "never", "without", "despite"}

OPINION_CUES = ["opinion", "column", "editorial", "view:", "views:", "analysis:", "comment:", "what i think", "my take", "should you", "why you should", "here's why"]
RUMOUR_CUES = ["reportedly", "sources said", "sources say", "people familiar", "according to sources", "rumour", "rumor", "speculation", "likely to", "said to be", "in talks", "mulls", "considering"]
SPECULATIVE_CUES = ["could", "may ", "might", "expected to", "set to", "poised to", "forecast", "predict"]


@dataclass
class Tags:
    topics: list[str]
    entities: list[dict]
    symbols: list[str]
    sentiment: float
    claim_type: str
    importance: float
    relevance: float
    why: list[str]


def _norm(text: str) -> str:
    return " " + re.sub(r"\s+", " ", text.lower()) + " "


def classify_topics(text: str) -> tuple[list[str], list[str]]:
    t = _norm(text)
    found, why = [], []
    for topic, words in TOPICS.items():
        hit = next((w for w in words if (" " + w.strip() + " ") in t or (w.endswith(" ") and w in t) or
                    re.search(r"\b" + re.escape(w.strip()) + r"\b", t)), None)
        if hit:
            found.append(topic)
            why.append(f"{topic}: '{hit.strip()}'")
    return found, why


_ALIAS: list[tuple[re.Pattern, str, str]] = []
_KIND: dict[str, str] = {}


def _alias_table() -> list[tuple[re.Pattern, str, str]]:
    if not _ALIAS:
        for sym, name, *_rest in INSTRUMENTS:
            aliases = set(_rest[5]) | {name}
            for a in aliases:
                if len(a) < 3:
                    continue
                flags = 0 if a.isupper() else re.IGNORECASE  # tickers like "ITC" must be upper-case
                _ALIAS.append((re.compile(r"(?<![\w&])" + re.escape(a) + r"(?![\w&])", flags), sym, a))
                _KIND[sym] = "index" if _rest[3] == "index" else "company"
    return _ALIAS


def extract_entities(text: str, extra_aliases: dict[str, list[str]] | None = None) -> tuple[list[dict], list[str]]:
    ents: dict[tuple, dict] = {}
    symbols: list[str] = []
    for pat, sym, alias in _alias_table():
        if pat.search(text):
            ents[("company", sym)] = {"type": _KIND.get(sym, "company"), "id": sym, "match": alias}
            if sym not in symbols:
                symbols.append(sym)
    for sym, aliases in (extra_aliases or {}).items():
        for a in aliases:
            if a and re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", text, re.IGNORECASE):
                ents[("company", sym)] = {"type": "company", "id": sym, "match": a}
                if sym not in symbols:
                    symbols.append(sym)
    padded = " " + text + " "
    for code, names in COUNTRIES.items():
        for n in names:
            if (n.endswith(" ") and n in padded) or re.search(r"(?<!\w)" + re.escape(n.strip()) + r"(?!\w)", text):
                ents[("country", code)] = {"type": "country", "id": code, "match": n.strip()}
                break
    low = text.lower()
    for sid, label in SECTORS.items():
        if re.search(r"\b" + re.escape(label.lower().split(" (")[0]) + r"\b", low):
            ents[("sector", sid)] = {"type": "sector", "id": sid, "match": label}
    return list(ents.values()), symbols


def sentiment(text: str) -> float:
    words = re.findall(r"[a-z][a-z\-]+", text.lower())
    score, n = 0.0, 0
    joined = " ".join(words)
    for phrase in ("record high", "profit rises"):
        if phrase in joined:
            score += 1
            n += 1
    for i, w in enumerate(words):
        s = 1 if w in POS else -1 if w in NEG else 0
        if not s:
            continue
        if any(x in NEGATORS for x in words[max(0, i - 3):i]):
            s = -s
        score += s
        n += 1
    return round(max(-1.0, min(1.0, score / max(3, n))), 3) if n else 0.0


def claim_type(title: str, summary: str, tier: str) -> str:
    t = _norm(title)
    s = _norm(summary)
    if any(c in t for c in OPINION_CUES) or "/opinion/" in s:
        return "opinion"
    if any(c in t or c in s for c in RUMOUR_CUES):
        return "rumour"
    if tier == "official":
        return "official"
    if any(c in t for c in SPECULATIVE_CUES):
        return "speculative"
    return "report"


MARKET_TOPICS = {"central_banks": 1.0, "banking_markets": 0.9, "corporate": 0.8, "macro": 0.8, "energy_commodities": 0.7,
                 "policy_regulation": 0.7, "trade": 0.7, "semis_robotics": 0.6, "technology_ai": 0.5, "geopolitics": 0.5,
                 "startups_vc_ma": 0.4, "employment": 0.4, "disasters": 0.5, "india_politics": 0.3, "science": 0.2}
TIER_WEIGHT = {"official": 1.0, "established": 0.8, "aggregator": 0.5, "other": 0.4}


def tag(title: str, summary: str, tier: str, follows: set[str] | None = None,
        extra_aliases: dict[str, list[str]] | None = None) -> Tags:
    text = f"{title}. {summary}"
    topics, why = classify_topics(text)
    entities, symbols = extract_entities(text, extra_aliases)
    sent = sentiment(text)
    ctype = claim_type(title, summary, tier)
    rel = max((MARKET_TOPICS.get(t, 0) for t in topics), default=0.0)
    if symbols:
        rel = max(rel, 0.8)
        why.append("names listed companies: " + ", ".join(symbols[:5]))
    followed = {e["id"] for e in entities} & (follows or set())
    imp = 0.45 * rel + 0.25 * TIER_WEIGHT.get(tier, 0.4) + 0.15 * min(1.0, abs(sent) * 2) + (0.15 if followed else 0)
    if followed:
        why.append("matches what you follow: " + ", ".join(sorted(followed)))
    if ctype in ("opinion", "rumour"):
        imp *= 0.7
    return Tags(topics, entities, symbols, sent, ctype, round(min(1.0, imp), 3), round(rel, 3), why)


STOP = set("a an the of to in on for and or with at by from as is are was were be been it its this that after over says said new".split())


def shingles(title: str) -> set[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in STOP]
    return {" ".join(words[i:i + 2]) for i in range(max(1, len(words) - 1))} | set(words)


def fingerprint(title: str) -> str:
    words = sorted(w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in STOP)
    return hashlib.sha1(" ".join(words).encode()).hexdigest()[:16]


def similarity(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


SYNDICATION = 0.85  # near-identical headline: syndicated copy of the same piece
SAME_STORY = 0.35   # same event, independently written
