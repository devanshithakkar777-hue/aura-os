"""Historical market data: versioned storage, performance statistics, period comparison,
historical analogues and fundamentals trends.

Versioning: every import/fetch is a dataset (provider, time, row count, SHA-256). If a later
dataset changes a past bar, the old value is kept in bar_revisions and reported, so backtests can
say exactly which data they used. Correlation with a past pattern is evidence of similarity, not
of cause: every analogue result says how often the pattern was actually followed by the outcome."""
from __future__ import annotations

import csv
import hashlib
import io
import math
from datetime import date, timedelta

from backend.market import mathx as M
from backend.market.providers import Bar, ProviderError, parse_csv
from backend.market.store import MarketStore, dumps, new_id, now_iso
from backend.market.universe import INSTRUMENTS


class History:
    def __init__(self, store: MarketStore) -> None:
        self.s = store
        self.seed()

    def seed(self) -> None:
        if self.s.meta("instruments_seeded"):
            return
        for sym, name, exch, country, cur, sector, industry, aliases, bench in INSTRUMENTS:
            self.s.run("INSERT OR IGNORE INTO instruments(symbol,name,exchange,country,currency,sector,industry,kind,aliases,benchmark)"
                       " VALUES(?,?,?,?,?,?,?,?,?,?)", (sym, name, exch, country, cur, sector, industry,
                                                       "index" if sector == "index" else "equity", dumps(aliases), bench))
        self.s.meta("instruments_seeded", "1")

    # ---- instruments -------------------------------------------------------------------------
    def instruments(self) -> list[dict]:
        rows = self.s.all("SELECT * FROM instruments ORDER BY country, symbol")
        cov = {r["symbol"]: r for r in self.s.all("SELECT symbol, COUNT(*) n, MIN(d) first_d, MAX(d) last_d FROM bars GROUP BY symbol")}
        for r in rows:
            c = cov.get(r["symbol"])
            r["coverage"] = {"bars": c["n"], "from": c["first_d"], "to": c["last_d"]} if c else None
        return rows

    def instrument(self, symbol: str) -> dict:
        r = self.s.one("SELECT * FROM instruments WHERE symbol=?", (symbol,))
        if not r:
            raise ValueError("instrument not found")
        return r

    def add_instrument(self, symbol: str, name: str, exchange: str, country: str, currency: str, sector: str = "",
                       industry: str = "", aliases: list[str] | None = None, benchmark: str = "",
                       delisted_on: str | None = None) -> dict:
        sym = symbol.strip().upper()
        if not sym:
            raise ValueError("symbol is required")
        self.s.run("INSERT INTO instruments(symbol,name,exchange,country,currency,sector,industry,aliases,benchmark,delisted_on) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET name=excluded.name, exchange=excluded.exchange, "
                   "country=excluded.country, currency=excluded.currency, sector=excluded.sector, industry=excluded.industry, "
                   "aliases=excluded.aliases, benchmark=excluded.benchmark, delisted_on=excluded.delisted_on",
                   (sym, name, exchange, country, currency, sector, industry, dumps(aliases or []), benchmark, delisted_on))
        return self.instrument(sym)

    # ---- storage -----------------------------------------------------------------------------
    def store_bars(self, symbol: str, bars: list[Bar], provider: str, note: str = "") -> dict:
        self.instrument(symbol)
        if not bars:
            raise ProviderError("no bars to store")
        h = hashlib.sha256("\n".join(f"{b.d},{b.open},{b.high},{b.low},{b.close},{b.volume}" for b in bars).encode()).hexdigest()
        did = new_id("ds")
        old = {r["d"]: r for r in self.s.all("SELECT d, close, dataset_id FROM bars WHERE symbol=? AND d BETWEEN ? AND ?",
                                              (symbol, bars[0].d, bars[-1].d))}
        revisions = [(symbol, b.d, old[b.d]["close"], b.close, old[b.d]["dataset_id"], did, now_iso())
                     for b in bars if b.d in old and abs(old[b.d]["close"] - b.close) > 1e-6 * max(1.0, abs(b.close))]
        self.s.run("INSERT INTO datasets(id,symbol,provider,fetched_at,first_d,last_d,n_rows,sha256,note) VALUES(?,?,?,?,?,?,?,?,?)",
                   (did, symbol, provider, now_iso(), bars[0].d, bars[-1].d, len(bars), h, note))
        self.s.many("INSERT INTO bars(symbol,d,open,high,low,close,volume,dataset_id) VALUES(?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(symbol,d) DO UPDATE SET open=excluded.open, high=excluded.high, low=excluded.low, "
                    "close=excluded.close, volume=excluded.volume, dataset_id=excluded.dataset_id",
                    [(symbol, b.d, b.open, b.high, b.low, b.close, b.volume, did) for b in bars])
        if revisions:
            self.s.many("INSERT INTO bar_revisions VALUES(?,?,?,?,?,?,?)", revisions)
        return {"dataset_id": did, "symbol": symbol, "provider": provider, "rows": len(bars), "from": bars[0].d,
                "to": bars[-1].d, "sha256": h, "note": note, "revised_past_bars": len(revisions)}

    def import_folder(self, folder) -> dict:
        """Import every CSV in `folder`. Files already imported unchanged are skipped (same SHA-256)."""
        from pathlib import Path
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        known = {r["symbol"] for r in self.s.all("SELECT symbol FROM instruments")}
        done = {r["v"] for r in self.s.all("SELECT v FROM meta WHERE k LIKE 'imported:%'")}
        results = []
        for f in sorted(folder.glob("*.csv")):
            raw = f.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if digest in done:
                results.append({"file": f.name, "status": "already imported"})
                continue
            sym = infer_symbol(f.name, known)
            if not sym:
                results.append({"file": f.name, "status": "skipped", "reason": "could not tell which instrument this is: "
                                "rename it to SYMBOL.csv (e.g. TCS.csv) or add the instrument first"})
                continue
            try:
                r = self.import_csv(sym, raw.decode("utf-8-sig", "replace"), source=f"csv:{f.name}")
            except (ProviderError, ValueError) as exc:
                results.append({"file": f.name, "symbol": sym, "status": "failed", "reason": str(exc)})
                continue
            self.s.meta(f"imported:{f.name}:{digest[:12]}", digest)
            results.append({"file": f.name, "symbol": sym, "status": "imported", "rows": r["rows"], "from": r["from"],
                            "to": r["to"], "revised_past_bars": r["revised_past_bars"]})
        return {"folder": str(folder), "files": results,
                "imported": sum(1 for r in results if r["status"] == "imported")}

    def import_csv(self, symbol: str, text: str, source: str = "csv") -> dict:
        bars, note = parse_csv(text)
        return self.store_bars(symbol, bars, source, note)

    def bars(self, symbol: str, start: str | None = None, end: str | None = None) -> list[dict]:
        sql, args = "SELECT d, open, high, low, close, volume, dataset_id FROM bars WHERE symbol=?", [symbol]
        if start:
            sql += " AND d >= ?"
            args.append(start)
        if end:
            sql += " AND d <= ?"
            args.append(end)
        return self.s.all(sql + " ORDER BY d", args)

    def datasets(self, symbol: str | None = None) -> list[dict]:
        if symbol:
            return self.s.all("SELECT * FROM datasets WHERE symbol=? ORDER BY fetched_at DESC", (symbol,))
        return self.s.all("SELECT * FROM datasets ORDER BY fetched_at DESC LIMIT 200")

    def revisions(self, symbol: str) -> list[dict]:
        return self.s.all("SELECT * FROM bar_revisions WHERE symbol=? ORDER BY at DESC, d", (symbol,))

    # ---- statistics --------------------------------------------------------------------------
    def stats(self, symbol: str, start: str | None = None, end: str | None = None) -> dict:
        b = self.bars(symbol, start, end)
        if len(b) < 2:
            return {"symbol": symbol, "available": False, "reason": "not enough price history stored for this period",
                    "from": start, "to": end}
        return {"symbol": symbol, "available": True, **compute_stats(b, self._bench(symbol, b))}

    def _bench(self, symbol: str, b: list[dict]) -> list[dict] | None:
        inst = self.s.one("SELECT benchmark FROM instruments WHERE symbol=?", (symbol,))
        if not inst or not inst["benchmark"]:
            return None
        bb = self.bars(inst["benchmark"], b[0]["d"], b[-1]["d"])
        return bb if len(bb) > 20 else None

    def compare_periods(self, symbol: str, periods: list[tuple[str, str]]) -> list[dict]:
        return [{"from": s, "to": e, **self.stats(symbol, s, e)} for s, e in periods]

    def analogues(self, symbol: str, window: int = 60, forward: int = 20, top: int = 10, universe: list[str] | None = None) -> dict:
        """Past windows (any stored instrument) whose price path most resembles the latest `window`
        days of `symbol`, and what happened in the `forward` days after each."""
        cur = self.bars(symbol)
        if len(cur) < window + 1:
            return {"available": False, "reason": f"need at least {window + 1} days of history for {symbol}"}
        target = _path([r["close"] for r in cur[-window - 1:]])
        cutoff = cur[-1]["d"]
        matches = []
        syms = universe or [r["symbol"] for r in self.s.all("SELECT DISTINCT symbol FROM bars")]
        for s in syms:
            b = self.bars(s)
            closes = [r["close"] for r in b]
            step = max(1, window // 6)
            for i in range(window, len(closes) - forward, step):
                if s == symbol and b[i + forward]["d"] >= _minus_days(cutoff, window * 2):
                    continue  # never compare a window with itself or peek at data overlapping the present
                c = M.corr(target, _path(closes[i - window:i + 1]))
                if c > 0.8:
                    matches.append({"symbol": s, "end": b[i]["d"], "similarity": round(c, 3),
                                    "forward_return": round(closes[i + forward] / closes[i] - 1, 4)})
        matches.sort(key=lambda m: -m["similarity"])
        picked, used = [], set()
        for m in matches:
            k = (m["symbol"], m["end"][:7])
            if k in used:
                continue
            used.add(k)
            picked.append(m)
            if len(picked) >= top:
                break
        fr = [m["forward_return"] for m in picked]
        base = self._base_rate(syms, forward)
        return {"available": True, "symbol": symbol, "window": window, "forward": forward, "as_of": cutoff, "analogues": picked,
                "analogue_up_rate": round(sum(1 for x in fr if x > 0) / len(fr), 3) if fr else None,
                "analogue_median_forward": round(M.quantile(fr, 0.5), 4) if fr else None,
                "base_up_rate": base, "n": len(picked),
                "caveat": "Similar past paths are context, not a prediction: compare the analogue up-rate with the base rate; "
                          "with fewer than 30 analogues the difference is usually noise."}

    def _base_rate(self, syms: list[str], forward: int) -> float | None:
        ups = tot = 0
        for s in syms:
            c = [r["close"] for r in self.bars(s)]
            for i in range(0, len(c) - forward, forward):
                tot += 1
                ups += c[i + forward] > c[i]
        return round(ups / tot, 3) if tot else None

    def rally_screen(self, window: int = 60, forward: int = 60, rally_pct: float = 0.95, top: int = 15) -> dict:
        """Find stocks whose latest path resembles the run-up before past major rallies (top 5% of
        forward returns), and measure whether that resemblance has historically meant anything."""
        syms = [r["symbol"] for r in self.s.all("SELECT DISTINCT b.symbol FROM bars b JOIN instruments i ON i.symbol=b.symbol "
                                                "WHERE i.kind='equity'")]
        templates, all_windows = [], []
        for s in syms:
            c = [r["close"] for r in self.bars(s)]
            fwd = [(i, c[i + forward] / c[i] - 1) for i in range(window, len(c) - forward - window, max(1, window // 4))]
            if len(fwd) < 10:
                continue
            thr = M.quantile([f for _, f in fwd], rally_pct)
            for i, f in fwd:
                p = _path(c[i - window:i + 1])
                all_windows.append((p, f >= thr))
                if f >= thr:
                    templates.append(p)
        if not templates:
            return {"available": False, "reason": "not enough stored history to identify past rallies (need several years per stock)"}
        # Does similarity to rally templates predict rallies out of the template set? (rough leave-in check, disclosed)
        sims = [(max(M.corr(p, t) for t in templates[:200] if t is not p), hit) for p, hit in all_windows[:1500]]
        hi = [h for s_, h in sims if s_ > 0.85]
        lift = (sum(hi) / len(hi)) / (sum(h for _, h in sims) / len(sims)) if hi and sims and sum(h for _, h in sims) else None
        out = []
        for s in syms:
            c = [r["close"] for r in self.bars(s)]
            if len(c) < window + 1:
                continue
            p = _path(c[-window - 1:])
            out.append({"symbol": s, "similarity_to_pre_rally_paths": round(max(M.corr(p, t) for t in templates), 3)})
        out.sort(key=lambda r: -r["similarity_to_pre_rally_paths"])
        return {"available": True, "templates": len(templates), "results": out[:top],
                "historical_lift": round(lift, 2) if lift else None,
                "caveat": ("historical_lift is how much more often high-similarity windows were followed by a rally than average "
                           "(1.0 = no information). It is measured in-sample and overstates usefulness; treat values near 1 as noise.")}

    # ---- fundamentals ------------------------------------------------------------------------
    def import_fundamentals_csv(self, text: str, source: str = "csv") -> dict:
        """Columns: symbol, period_end (YYYY-MM-DD), metric, value[, unit][, filed_at]. Metrics used by
        screens: revenue, net_income, eps, operating_income, total_debt, equity, operating_cash_flow."""
        rdr = csv.DictReader(io.StringIO(text.lstrip("﻿")))
        need = {"symbol", "period_end", "metric", "value"}
        if not rdr.fieldnames or not need <= {f.strip().lower() for f in rdr.fieldnames}:
            raise ProviderError("fundamentals CSV needs columns: symbol, period_end, metric, value")
        rows = []
        for r in rdr:
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            try:
                rows.append((r["symbol"].upper(), r["period_end"], r["metric"].lower(), float(r["value"].replace(",", "")),
                             r.get("unit", ""), source, r.get("filed_at") or None))
            except ValueError:
                continue
        self.s.many("INSERT OR REPLACE INTO fundamentals VALUES(?,?,?,?,?,?,?)", rows)
        return {"rows": len(rows), "symbols": sorted({r[0] for r in rows})}

    def fundamentals(self, symbol: str, as_of: str | None = None) -> dict:
        sql, args = "SELECT * FROM fundamentals WHERE symbol=?", [symbol]
        if as_of:  # point-in-time: only figures already filed by as_of (prevents look-ahead)
            sql += " AND COALESCE(filed_at, date(period_end, '+60 days')) <= ?"
            args.append(as_of)
        rows = self.s.all(sql + " ORDER BY period_end", args)
        by: dict[str, list[tuple[str, float]]] = {}
        for r in rows:
            by.setdefault(r["metric"], []).append((r["period_end"], r["value"]))
        trends = {}
        for m, pts in by.items():
            vals = [v for _, v in pts]
            t = {"latest": pts[-1], "points": len(pts)}
            if len(vals) >= 5:  # quarterly: compare with the same quarter a year earlier
                yoy = [(vals[i] / vals[i - 4] - 1) if vals[i - 4] else None for i in range(4, len(vals))]
                yoy = [y for y in yoy if y is not None]
                if yoy:
                    t["yoy_growth"] = round(yoy[-1], 4)
                    if len(yoy) >= 2:
                        t["growth_accelerating"] = yoy[-1] > yoy[-2]
            trends[m] = t
        rev, ni = by.get("revenue"), by.get("net_income")
        if rev and ni:
            margins = [(d, n / r) for (d, r), (_, n) in zip(rev, ni) if r]
            if margins:
                trends["net_margin"] = {"latest": margins[-1], "points": len(margins),
                                        "improving": len(margins) >= 5 and margins[-1][1] > margins[-5][1]}
        return {"symbol": symbol, "available": bool(rows), "as_of": as_of, "metrics": trends,
                "sources": sorted({r["source"] for r in rows})}


# BSE scrip codes for the seeded companies (BSE downloads are named by code)
BSE_CODES = {"500325": "RELIANCE", "532540": "TCS", "500209": "INFY", "500180": "HDFCBANK", "532174": "ICICIBANK",
             "500112": "SBIN"}
INDEX_NAMES = {"NIFTY 50": "NIFTY50", "NIFTY50": "NIFTY50", "SENSEX": "SENSEX", "S&P BSE SENSEX": "SENSEX"}


def infer_symbol(filename: str, known: set[str]) -> str | None:
    """Symbol from a download's file name: NSE quote files ("Quote-Equity-TCS-EQ-01-12-2021-to-...csv"),
    NSE index files ("NIFTY 50_Historical_PR_...csv"), BSE files named by scrip code ("532540.csv"),
    or simply SYMBOL.csv / SYMBOL_anything.csv."""
    import re as _re
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].rsplit(".", 1)[0]
    m = _re.match(r"(?i)quote-equity-(.+?)-(eq|be|bz|sm)-", stem)
    if m and m.group(1).upper() in known:
        return m.group(1).upper()
    up = stem.upper().replace("_", " ")
    for name, sym in INDEX_NAMES.items():
        if up.startswith(name + " ") or up == name:
            return sym
    code = _re.match(r"(\d{6})", stem)
    if code and code.group(1) in BSE_CODES:
        return BSE_CODES[code.group(1)]
    first = _re.split(r"[ _\-.]", stem)[0].upper()
    if first in known:
        return first
    return stem.upper() if stem.upper() in known else None


def _path(closes: list[float]) -> list[float]:
    base = closes[0]
    return [math.log(c / base) for c in closes]


def _minus_days(d: str, n: int) -> str:
    return (date.fromisoformat(d) - timedelta(days=int(n * 1.5))).isoformat()


def compute_stats(b: list[dict], bench: list[dict] | None = None) -> dict:
    closes = [r["close"] for r in b]
    rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
    days = (date.fromisoformat(b[-1]["d"]) - date.fromisoformat(b[0]["d"])).days or 1
    total = closes[-1] / closes[0] - 1
    vols = [r["volume"] for r in b if r.get("volume")]
    yearly: dict[str, list[float]] = {}
    for r in b:
        yearly.setdefault(r["d"][:4], []).append(r["close"])
    out = {
        "from": b[0]["d"], "to": b[-1]["d"], "trading_days": len(b), "first_close": closes[0], "last_close": closes[-1],
        "total_return": round(total, 4), "cagr": round((1 + total) ** (365.25 / days) - 1, 4) if days > 180 else None,
        "annual_volatility": round(M.std(rets) * math.sqrt(252), 4), "max_drawdown": round(M.max_drawdown(closes), 4),
        "best_day": round(max(rets), 4), "worst_day": round(min(rets), 4),
        "avg_volume": round(M.mean(vols)) if vols else None,
        "calendar_returns": {y: round(v[-1] / v[0] - 1, 4) for y, v in yearly.items() if len(v) > 5},
        "dataset_ids": sorted({r["dataset_id"] for r in b}),
    }
    if bench:
        bm = {r["d"]: r["close"] for r in bench}
        common = [r for r in b if r["d"] in bm]
        if len(common) > 30:
            sr = [common[i]["close"] / common[i - 1]["close"] - 1 for i in range(1, len(common))]
            br = [bm[common[i]["d"]] / bm[common[i - 1]["d"]] - 1 for i in range(1, len(common))]
            vb = M.std(br) ** 2
            out["beta"] = round(M.corr(sr, br) * M.std(sr) * M.std(br) / vb, 3) if vb else None
            out["benchmark_return"] = round(bm[common[-1]["d"]] / bm[common[0]["d"]] - 1, 4)
            out["excess_return"] = round(total - out["benchmark_return"], 4)
    return out
