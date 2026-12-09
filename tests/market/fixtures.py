"""Offline fixtures: feeds in the real formats (RSS 2.0, Atom, GDELT DOC JSON) and synthetic prices."""
from __future__ import annotations

import json
import math
import random
from datetime import date, datetime, timedelta, timezone

NOW = datetime.now(timezone.utc)


def rfc822(hours_ago: float) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%a, %d %b %Y %H:%M:%S +0000")


def rss(items: list[tuple[str, str, str, float]]) -> str:
    body = "".join(f"<item><title>{t}</title><link>{u}</link><description>{d}</description><pubDate>{rfc822(h)}</pubDate></item>"
                   for t, u, d, h in items)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'


def atom(items: list[tuple[str, str, float]]) -> str:
    body = "".join(f'<entry><title>{t}</title><link rel="alternate" href="{u}"/><updated>{(NOW - timedelta(hours=h)).isoformat()}</updated></entry>'
                   for t, u, h in items)
    return f'<feed xmlns="http://www.w3.org/2005/Atom"><title>x</title>{body}</feed>'


def gdelt(items: list[tuple[str, str, str]]) -> str:
    return json.dumps({"articles": [{"url": u, "title": t, "seendate": NOW.strftime("%Y%m%dT%H%M%SZ"), "domain": d,
                                     "language": "English", "sourcecountry": "India"} for t, u, d in items]})


RBI = rss([("RBI keeps repo rate unchanged at 5.50 per cent", "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=1",
            "Monetary Policy Committee decision", 3)])
ET = rss([
    ("RBI keeps repo rate unchanged, Sensex rises", "https://economictimes.indiatimes.com/markets/rbi-policy/articleshow/1.cms?utm_source=rss", "Markets cheer RBI policy", 2),
    ("Crude oil prices surge as OPEC cuts output; paint stocks fall", "https://economictimes.indiatimes.com/markets/oil/articleshow/2.cms", "Brent jumps", 5),
    ("Opinion: Why you should not chase Nifty highs", "https://economictimes.indiatimes.com/opinion/3.cms", "column", 6),
    ("Infosys reportedly in talks to acquire US firm, sources say", "https://economictimes.indiatimes.com/tech/4.cms", "people familiar", 4),
])
MINT = rss([
    ("Crude oil prices surge after OPEC output cut", "https://www.livemint.com/market/oil-5.html", "Brent crude jumps 4%", 4),
    ("HT copy: Crude oil prices surge after OPEC output cut", "https://www.hindustantimes.com/business/oil-6.html", "same group", 4),
])
GDELT = gdelt([("Crude oil prices surge after OPEC output cut", "https://www.business-standard.com/markets/oil-7.html", "business-standard.com"),
               ("Crude oil prices surge after OPEC output cut", "https://www.business-standard.com/markets/oil-7.html?utm_medium=x", "business-standard.com")])


def fake_fetch(routes: dict[str, tuple[int, str]]):
    calls = []

    def f(url: str):
        calls.append(url)
        for k, v in routes.items():
            if k in url:
                return v
        return 0, "no route in fixture"
    f.calls = calls  # type: ignore[attr-defined]
    return f


def business_days(n: int, end: date | None = None) -> list[str]:
    d = end or date(2026, 12, 4)
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def random_walk(n: int = 1400, seed: int = 1, drift: float = 0.0003, vol: float = 0.015, start: float = 100.0) -> list[dict]:
    rng = random.Random(seed)
    c, out = start, []
    for d in business_days(n):
        c *= math.exp(drift + rng.gauss(0, vol))
        out.append({"d": d, "open": c, "high": c * 1.01, "low": c * 0.99, "close": round(c, 4), "volume": rng.randint(900_000, 1_100_000)})
    return out


def predictable(n: int = 1400, seed: int = 2) -> list[dict]:
    """Strong mean reversion of 5-day returns: a learnable pattern (for the skill-detection test)."""
    rng = random.Random(seed)
    c, out, rets = 100.0, [], []
    for d in business_days(n):
        r5 = sum(rets[-5:])
        r = -0.3 * r5 + rng.gauss(0, 0.01)
        rets.append(r)
        c *= math.exp(r)
        out.append({"d": d, "open": c, "high": c, "low": c, "close": round(c, 5), "volume": 1_000_000})
    return out


def to_csv(bars: list[dict]) -> str:
    return "Date,Open,High,Low,Close,Volume\n" + "\n".join(f"{b['d']},{b['open']},{b['high']},{b['low']},{b['close']},{b['volume']}" for b in bars)
