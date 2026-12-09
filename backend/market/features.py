"""Point-in-time features. Every feature at index i uses only bars[0..i] (no look-ahead); a unit
test changes future bars and checks past features are unchanged."""
from __future__ import annotations

import math

from backend.market import mathx as M

HORIZONS = {"1d": 1, "5d": 5, "1m": 21, "3m": 63, "6m": 126, "12m": 252}
FEATURES = ["ret_1d", "ret_5d", "ret_20d", "ret_60d", "vol_20d", "rsi_14", "volume_z_20", "dist_ma50", "drawdown_60d"]
WARMUP = 61


def rsi(closes: list[float], n: int = 14) -> float:
    if len(closes) <= n:
        return 50.0
    gains = losses = 0.0
    for i in range(len(closes) - n, len(closes)):
        ch = closes[i] - closes[i - 1]
        gains += max(0.0, ch)
        losses += max(0.0, -ch)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


def features_at(closes: list[float], volumes: list[float | None], i: int) -> list[float] | None:
    if i < WARMUP - 1:
        return None
    c = closes[: i + 1]
    lr = lambda k: math.log(c[-1] / c[-1 - k])  # noqa: E731
    rets = [math.log(c[j] / c[j - 1]) for j in range(len(c) - 20, len(c))]
    vol20 = M.std(rets) * math.sqrt(252)
    v = [x for x in volumes[max(0, i - 20): i + 1] if x]
    vz = 0.0
    if len(v) >= 10 and volumes[i]:
        lv = [math.log(x) for x in v[:-1]]
        s = M.std(lv)
        vz = (math.log(volumes[i]) - M.mean(lv)) / s if s else 0.0
    ma50 = M.mean(c[-50:])
    hi60 = max(c[-60:])
    return [lr(1), lr(5), lr(20), lr(60), vol20, (rsi(c) - 50) / 50, max(-5.0, min(5.0, vz)), c[-1] / ma50 - 1, c[-1] / hi60 - 1]


def build(bars: list[dict], horizon: int) -> tuple[list[list[float] | None], list[float | None]]:
    closes = [b["close"] for b in bars]
    vols = [b.get("volume") for b in bars]
    X = [features_at(closes, vols, i) for i in range(len(bars))]
    y = [math.log(closes[i + horizon] / closes[i]) if i + horizon < len(closes) else None for i in range(len(bars))]
    return X, y


def ewma_vol(closes: list[float], lam: float = 0.94) -> float:
    """RiskMetrics-style daily volatility estimate."""
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 250), len(closes))]
    if not rets:
        return 0.0
    var = rets[0] ** 2
    for r in rets[1:]:
        var = lam * var + (1 - lam) * r * r
    return math.sqrt(var)
