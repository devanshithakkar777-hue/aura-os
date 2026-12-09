"""Walk-forward backtesting and validation.

* Expanding window, refit every `refit` days. A training sample at day j is only used once its
  target is known (j + h <= prediction day): purged, no look-ahead.
* Out-of-sample predictions are split in time: the first half chooses the model (validation), the
  second half reports performance (test), so the reported numbers are not chosen after the fact.
* Metrics: directional accuracy, precision/recall (up), MAE/RMSE of returns, Brier score, log
  loss, calibration table and ECE, a long/flat strategy with transaction costs and slippage
  (Sharpe, max drawdown) against buy-and-hold, and results split by volatility and trend regime.
* "Skill earned" only when the chosen model's test Brier beats climatology and a block-bootstrap
  95% interval of the improvement stays above zero, with at least 100 test predictions.
* Survivorship: a single-stock backtest uses the stock's own history; screens across many stocks
  are only as survivorship-free as the instruments stored (add delisted ones via CSV import)."""
from __future__ import annotations

import math
import random

from backend.market import features as Fe
from backend.market import mathx as M
from backend.market.models import all_models, logret_to_simple

DEFAULT_COST_BPS = 10.0  # brokerage + taxes, per side (India delivery trades are roughly this order)
DEFAULT_SLIPPAGE_BPS = 5.0
P_THRESHOLD = 0.05  # go long when P(up) > 0.5 + threshold


def walk_forward(bars: list[dict], horizon: int, min_train: int = 500, refit: int = 63, models=None) -> dict:
    X, y = Fe.build(bars, horizon)
    n = len(bars)
    start = Fe.WARMUP + min_train
    last = n - 1 - horizon
    if last - start < 60:
        return {"available": False, "reason": f"need about {start + horizon + 60 + 1} trading days of history; have {n}"}
    names = [m.name for m in (models or all_models())]
    preds: dict[str, list[dict]] = {k: [] for k in names}
    i = start
    while i <= last:
        train = [(X[j], y[j]) for j in range(Fe.WARMUP - 1, i - horizon + 1) if X[j] is not None and y[j] is not None]
        fitted = [m.fit([t[0] for t in train], [t[1] for t in train]) for m in (models or all_models())]
        for k in range(i, min(i + refit, last + 1)):
            for m in fitted:
                p, mu = m.predict(X[k])
                preds[m.name].append({"i": k, "d": bars[k]["d"], "p": p, "mu": mu, "y": y[k],
                                      "vol": X[k][4], "trend": X[k][7] > 0})
        i += refit
    half = len(preds[names[0]]) // 2
    val = {k: v[:half] for k, v in preds.items()}
    test = {k: v[half:] for k, v in preds.items()}
    val_brier = {k: brier(v) for k, v in val.items()}
    learned = [k for k in names if k not in ("random_walk", "climatology")]
    chosen = min(learned, key=lambda k: val_brier[k]) if learned else "climatology"
    results = {k: metrics(v, horizon) for k, v in test.items()}
    imp = bootstrap_improvement(test["climatology"], test[chosen], block=max(5, horizon)) if "climatology" in test else None
    earned = bool(imp and imp["lo"] > 0 and len(test[chosen]) >= 100)
    return {
        "available": True, "horizon": horizon, "n_bars": n, "from": bars[0]["d"], "to": bars[-1]["d"],
        "oos_from": preds[names[0]][0]["d"], "validation_to": test[names[0]][0]["d"], "test_n": len(test[chosen]),
        "chosen_model": chosen, "validation_brier": {k: round(v, 5) for k, v in val_brier.items()},
        "test": results, "brier_improvement_vs_climatology": imp, "skill_earned": earned,
        "verdict": verdict(earned, results.get(chosen, {}), results.get("climatology", {}), imp),
        "settings": {"min_train": min_train, "refit_every": refit, "cost_bps": DEFAULT_COST_BPS, "slippage_bps": DEFAULT_SLIPPAGE_BPS,
                     "long_threshold": 0.5 + P_THRESHOLD, "purged": True},
        "notes": ["Overlapping multi-day targets make consecutive predictions correlated; the bootstrap uses blocks to allow for it.",
                  "Past performance in a backtest does not guarantee future results."],
    }


def brier(rows: list[dict]) -> float:
    return M.mean([(r["p"] - (1.0 if r["y"] > 0 else 0.0)) ** 2 for r in rows]) if rows else float("nan")


def calibration(rows: list[dict], bins: int = 10) -> tuple[list[dict], float]:
    table, ece = [], 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        sel = [r for r in rows if lo <= r["p"] < hi or (b == bins - 1 and r["p"] == 1.0)]
        if not sel:
            continue
        mp = M.mean([r["p"] for r in sel])
        fr = M.mean([1.0 if r["y"] > 0 else 0.0 for r in sel])
        table.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(sel), "mean_forecast": round(mp, 3), "observed_up": round(fr, 3)})
        ece += len(sel) / len(rows) * abs(mp - fr)
    return table, round(ece, 4)


def metrics(rows: list[dict], horizon: int) -> dict:
    if not rows:
        return {}
    ups = [r["y"] > 0 for r in rows]
    calls = [r["p"] > 0.5 for r in rows]
    tp = sum(1 for u, c in zip(ups, calls) if u and c)
    fp = sum(1 for u, c in zip(ups, calls) if not u and c)
    fn = sum(1 for u, c in zip(ups, calls) if u and not c)
    err = [logret_to_simple(r["mu"]) - logret_to_simple(r["y"]) for r in rows]
    ll = M.mean([-math.log(r["p"] if u else 1 - r["p"]) for r, u in zip(rows, ups)])
    cal, ece = calibration(rows)
    out = {
        "n": len(rows), "directional_accuracy": round(sum(1 for u, c in zip(ups, calls) if u == c) / len(rows), 4),
        "precision_up": round(tp / (tp + fp), 4) if tp + fp else None, "recall_up": round(tp / (tp + fn), 4) if tp + fn else None,
        "mae": round(M.mean([abs(e) for e in err]), 5), "rmse": round(math.sqrt(M.mean([e * e for e in err])), 5),
        "brier": round(brier(rows), 5), "log_loss": round(ll, 5), "calibration": cal, "ece": ece,
        "base_up_rate": round(sum(ups) / len(ups), 4), "strategy": strategy(rows, horizon),
    }
    med = M.quantile([r["vol"] for r in rows], 0.5)
    out["regimes"] = {
        "high_volatility": _sub(rows, lambda r: r["vol"] > med), "low_volatility": _sub(rows, lambda r: r["vol"] <= med),
        "uptrend": _sub(rows, lambda r: r["trend"]), "downtrend": _sub(rows, lambda r: not r["trend"]),
    }
    return out


def _sub(rows, f):
    s = [r for r in rows if f(r)]
    if len(s) < 20:
        return {"n": len(s)}
    return {"n": len(s), "brier": round(brier(s), 5),
            "directional_accuracy": round(M.mean([1.0 if (r["p"] > 0.5) == (r["y"] > 0) else 0.0 for r in s]), 4)}


def strategy(rows: list[dict], horizon: int, cost_bps: float = DEFAULT_COST_BPS, slip_bps: float = DEFAULT_SLIPPAGE_BPS) -> dict:
    """Long/flat, rebalanced every `horizon` days on non-overlapping periods (never short, never
    leveraged). Costs are charged on every entry and exit."""
    steps = rows[::horizon]
    pos_prev, eq, bh = 0, [1.0], [1.0]
    rets, bh_rets, trades = [], [], 0
    for r in steps:
        pos = 1 if r["p"] > 0.5 + P_THRESHOLD else 0
        cost = (cost_bps + slip_bps) / 1e4 * abs(pos - pos_prev)
        trades += abs(pos - pos_prev)
        g = logret_to_simple(r["y"])
        sr = pos * g - cost
        rets.append(sr)
        bh_rets.append(g)
        eq.append(eq[-1] * (1 + sr))
        bh.append(bh[-1] * (1 + g))
        pos_prev = pos
    ann = math.sqrt(252 / horizon)
    sh = lambda x: round(M.mean(x) / M.std(x) * ann, 3) if len(x) > 2 and M.std(x) else None  # noqa: E731
    return {"periods": len(steps), "trades": trades, "total_return": round(eq[-1] - 1, 4), "sharpe": sh(rets),
            "max_drawdown": round(M.max_drawdown(eq), 4), "time_in_market": round(M.mean([1.0 if r > 0 or r < 0 else 0.0 for r in rets]), 3),
            "buy_hold_return": round(bh[-1] - 1, 4), "buy_hold_sharpe": sh(bh_rets), "buy_hold_max_drawdown": round(M.max_drawdown(bh), 4)}


def bootstrap_improvement(base: list[dict], model: list[dict], block: int = 5, n: int = 400, seed: int = 7) -> dict | None:
    if len(base) != len(model) or len(base) < 2 * block:
        return None
    d = [(b["p"] - (b["y"] > 0)) ** 2 - (m["p"] - (m["y"] > 0)) ** 2 for b, m in zip(base, model)]
    rng = random.Random(seed)
    nb = len(d) // block
    stats = []
    for _ in range(n):
        s = []
        for _ in range(nb):
            k = rng.randrange(0, len(d) - block + 1)
            s.extend(d[k:k + block])
        stats.append(M.mean(s))
    return {"mean": round(M.mean(d), 6), "lo": round(M.quantile(stats, 0.025), 6), "hi": round(M.quantile(stats, 0.975), 6)}


def verdict(earned: bool, chosen: dict, clim: dict, imp: dict | None) -> str:
    if not chosen:
        return "Not enough data to evaluate."
    if earned:
        return (f"The model beat the climatology baseline out of sample (Brier {chosen['brier']} vs {clim.get('brier')}); "
                f"the improvement is small but statistically distinguishable from zero. Treat its probabilities as modest evidence.")
    return (f"No demonstrated skill: out of sample the model did not reliably beat simply using the historical up-rate "
            f"(Brier {chosen['brier']} vs {clim.get('brier')}). Its forecasts are shown as unvalidated and should not be relied on.")
