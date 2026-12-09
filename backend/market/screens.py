"""Opportunity and risk screens over stored data. A finding is a lead for research, not a buy or
sell signal; each carries the evidence behind it, an evidence-quality grade and its uncertainty."""
from __future__ import annotations

import math

from backend.market import mathx as M


def _closes(bars):
    return [b["close"] for b in bars]


def unusual_volume(sym: str, bars: list[dict], z_thr: float = 3.0) -> dict | None:
    v = [b["volume"] for b in bars[-61:] if b.get("volume")]
    if len(v) < 40 or not bars[-1].get("volume"):
        return None
    lv = [math.log(x) for x in v[:-1]]
    s = M.std(lv)
    z = (math.log(bars[-1]["volume"]) - M.mean(lv)) / s if s else 0
    if z < z_thr:
        return None
    ch = bars[-1]["close"] / bars[-2]["close"] - 1
    return {"symbol": sym, "kind": "unusual_volume", "as_of": bars[-1]["d"], "significance": round(min(1, z / 6), 3),
            "evidence": [f"volume {bars[-1]['volume']:.0f} is {z:.1f} standard deviations above its 60-day norm",
                         f"price change that day {ch:+.2%}"], "direction": "up" if ch > 0 else "down"}


def breakout(sym: str, bars: list[dict]) -> dict | None:
    c = _closes(bars)
    if len(c) < 253:
        return None
    if c[-1] >= max(c[-253:-1]):
        return {"symbol": sym, "kind": "52_week_high", "as_of": bars[-1]["d"], "significance": 0.5,
                "evidence": [f"close {c[-1]:.2f} is at or above its 52-week high {max(c[-253:-1]):.2f}"], "direction": "up"}
    return None


def risk_flags(sym: str, bars: list[dict]) -> list[dict]:
    c = _closes(bars)
    out = []
    if len(c) < 260:
        return out
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    v20, v1y = M.std(r[-20:]) * 252 ** 0.5, M.std(r[-252:]) * 252 ** 0.5
    if v1y and v20 > 1.5 * v1y:
        out.append({"symbol": sym, "kind": "volatility_spike", "as_of": bars[-1]["d"], "significance": round(min(1, v20 / v1y / 3), 3),
                    "evidence": [f"20-day volatility {v20:.0%} vs 1-year {v1y:.0%}"], "direction": "risk"})
    dd = c[-1] / max(c[-253:]) - 1
    if dd < -0.25:
        out.append({"symbol": sym, "kind": "deep_drawdown", "as_of": bars[-1]["d"], "significance": round(min(1, -dd), 3),
                    "evidence": [f"{dd:.0%} below its 52-week high"], "direction": "risk"})
    if c[-1] < M.mean(c[-200:]) and M.mean(c[-50:]) < M.mean(c[-200:]):
        out.append({"symbol": sym, "kind": "downtrend", "as_of": bars[-1]["d"], "significance": 0.3,
                    "evidence": ["price and 50-day average are below the 200-day average"], "direction": "risk"})
    return out


def fundamentals_vs_price(sym: str, fund: dict, bars: list[dict], sector_median_6m: float | None) -> dict | None:
    """Improving fundamentals that the price has not (yet) reflected."""
    m = fund.get("metrics", {})
    signals = []
    for k in ("revenue", "net_income", "eps", "operating_income"):
        t = m.get(k, {})
        if t.get("yoy_growth") is not None and t["yoy_growth"] > 0.1 and t.get("growth_accelerating"):
            signals.append(f"{k.replace('_', ' ')} up {t['yoy_growth']:.0%} year on year and accelerating")
    if m.get("net_margin", {}).get("improving"):
        signals.append("net margin higher than a year ago")
    if len(signals) < 2 or len(bars) < 127:
        return None
    r6 = bars[-1]["close"] / bars[-127]["close"] - 1
    lag = sector_median_6m is not None and r6 < sector_median_6m
    if r6 > 0.15 and not lag:
        return None
    return {"symbol": sym, "kind": "fundamentals_ahead_of_price", "as_of": bars[-1]["d"], "significance": round(0.3 + 0.1 * len(signals), 3),
            "evidence": signals + [f"6-month price change {r6:+.0%}" + (f" vs sector median {sector_median_6m:+.0%}" if sector_median_6m is not None else "")],
            "direction": "up"}


def grade(finding: dict, data_days: int, fundamentals_source: str | None = None) -> dict:
    q = "B"
    if finding["kind"] == "fundamentals_ahead_of_price":
        q = "B" if fundamentals_source and fundamentals_source != "csv" else "C"
    if data_days < 260:
        q = "C"
    unc = {"unusual_volume": "Volume spikes often reflect index rebalancing, block deals or news already public.",
           "52_week_high": "Momentum can persist or reverse; highs are also where profit-taking happens.",
           "fundamentals_ahead_of_price": "The market may know something the figures don't show (guidance, one-offs, governance).",
           "volatility_spike": "Volatility clusters; it can calm as fast as it rose.",
           "deep_drawdown": "A fallen price can keep falling; check why it fell.",
           "downtrend": "Trend signals lag and whipsaw in sideways markets.",
           "news_catalyst": "News effects are often short-lived or already priced."}.get(finding["kind"], "")
    finding["evidence_quality"] = q
    finding["uncertainty"] = unc
    finding["score"] = round(finding["significance"] * {"A": 1, "B": 0.8, "C": 0.6}[q], 3)
    return finding
