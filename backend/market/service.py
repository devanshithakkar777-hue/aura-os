"""MarketService: the one entry point the API, missions and agents use."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from backend.market import DISCLAIMER
from backend.market import features as Fe
from backend.market import mathx as M
from backend.market import screens as S
from backend.market.analysis import company_report, why_moved
from backend.market.backtest import walk_forward
from backend.market.feeds import GDELT_CREDIT
from backend.market.graph import Graph
from backend.market.history import History
from backend.market.impact import ImpactAnalyzer
from backend.market.ledger import Ledger
from backend.market.models import by_name, interval, logret_to_simple
from backend.market.net import Fetch, http_get
from backend.market.news import NewsEngine
from backend.market.providers import ProviderError, registry, world_bank
from backend.market.store import MarketStore, dumps, new_id, now_iso

KEY_NAMES = {"stooq": "MARKET_STOOQ_KEY", "twelvedata": "MARKET_TWELVEDATA_KEY"}


class MarketService:
    def __init__(self, path: Path | str, secrets=None, fetch: Fetch | None = None, evidence=None,
                 imports_dir: Path | str | None = None) -> None:
        self.store = MarketStore(path)
        self.imports_dir = Path(imports_dir) if imports_dir else Path(path).parent.parent / "market_imports"
        self.fetch = fetch or http_get
        self.secrets = secrets
        self.news = NewsEngine(self.store, self.fetch, evidence)
        self.history = History(self.store)
        self.graph = Graph(self.store)
        self.impact = ImpactAnalyzer(self.store, self.graph, self.history)
        self.ledger = Ledger(self.store)
        self.providers = registry(self.fetch)

    # ---- providers ---------------------------------------------------------------------------
    def _key(self, provider: str) -> str | None:
        n = KEY_NAMES.get(provider)
        return self.secrets.get(n, env_fallback=False) if (n and self.secrets) else None

    def provider_status(self) -> list[dict]:
        return [{"name": p.name, "needs_key": p.needs_key, "key_set": bool(self._key(p.name)) if p.needs_key else None,
                 "licence": p.licence, "coverage": p.coverage} for p in self.providers.values()]

    def set_key(self, provider: str, key: str) -> None:
        if provider not in KEY_NAMES:
            raise ValueError("this provider does not take a key")
        if not self.secrets:
            raise ValueError("no secret store")
        self.secrets.set(KEY_NAMES[provider], key.strip())

    def fetch_prices(self, symbol: str, provider: str) -> dict:
        inst = self.history.instrument(symbol)
        p = self.providers.get(provider)
        if not p:
            raise ValueError("unknown provider")
        bars, note = p.daily(symbol, inst["exchange"], self._key(provider))
        return self.history.store_bars(symbol, bars, provider, note)

    def import_folder(self) -> dict:
        return self.history.import_folder(self.imports_dir)

    def macro(self, country: str, indicator: str) -> dict:
        return world_bank(self.fetch, country, indicator)

    # ---- backtests and forecasts -------------------------------------------------------------
    def backtest(self, symbol: str, horizon: int, min_train: int = 500, refit: int = 63) -> dict:
        bars = self.history.bars(symbol)
        res = walk_forward(bars, horizon, min_train=min_train, refit=refit)
        if not res.get("available"):
            return res
        bid = new_id("bt")
        ds = sorted({b["dataset_id"] for b in bars})
        self.store.run("INSERT INTO backtests VALUES(?,?,?,?,?,?,?)",
                       (bid, now_iso(), symbol, horizon, dumps(ds), dumps({"min_train": min_train, "refit": refit}), dumps(res)))
        return {"id": bid, "symbol": symbol, "dataset_ids": ds, **res}

    def latest_backtest(self, symbol: str, horizon: int) -> dict | None:
        return self.store.one("SELECT * FROM backtests WHERE symbol=? AND horizon=? ORDER BY created_at DESC LIMIT 1", (symbol, horizon))

    def backtests(self, symbol: str | None = None) -> list[dict]:
        rows = self.store.all("SELECT id, created_at, symbol, horizon, results FROM backtests " +
                              ("WHERE symbol=? " if symbol else "") + "ORDER BY created_at DESC LIMIT 100", (symbol,) if symbol else ())
        return [{"id": r["id"], "created_at": r["created_at"], "symbol": r["symbol"], "horizon": r["horizon"],
                 "chosen_model": r["results"].get("chosen_model"), "skill_earned": r["results"].get("skill_earned"),
                 "verdict": r["results"].get("verdict")} for r in rows]

    def forecast(self, symbol: str, horizon: int, record: bool = True) -> dict:
        bars = self.history.bars(symbol)
        if len(bars) < Fe.WARMUP + 250 + horizon:
            return {"available": False, "reason": f"need at least {Fe.WARMUP + 250 + horizon} trading days of {symbol} history; have {len(bars)}"}
        bt = self.latest_backtest(symbol, horizon)
        if not bt or bt["results"].get("to") != bars[-1]["d"]:
            fresh = self.backtest(symbol, horizon)
            bt = self.latest_backtest(symbol, horizon) if fresh.get("available") else None
        res = bt["results"] if bt else {}
        model_name = res.get("chosen_model", "climatology")
        X, y = Fe.build(bars, horizon)
        train = [(x, t) for x, t in zip(X, y) if x is not None and t is not None]
        m = by_name(model_name).fit([a for a, _ in train], [b for _, b in train])
        x_now = X[-1]
        p, mu = m.predict(x_now)
        q05, q50, q95 = (logret_to_simple(interval(m, mu, q)) for q in (0.05, 0.5, 0.95))
        vol = Fe.ewma_vol([b["close"] for b in bars]) * horizon ** 0.5
        clim = by_name("climatology").fit([a for a, _ in train], [b for _, b in train])
        earned = bool(res.get("skill_earned"))
        sent = self._recent_sentiment(symbol, bars[-1]["d"])
        evidence = {
            "features": dict(zip(Fe.FEATURES, [round(v, 5) for v in x_now])),
            "backtest": {"id": bt["id"] if bt else None, "verdict": res.get("verdict"), "test_brier": res.get("test", {}).get(model_name, {}).get("brier"),
                         "climatology_brier": res.get("test", {}).get("climatology", {}).get("brier"),
                         "calibration": res.get("test", {}).get(model_name, {}).get("calibration")},
            "historical_up_rate": round(clim.p, 4), "recent_news": sent,
            "upcoming_catalysts": "No event calendar is connected; check results dates and policy meetings yourself.",
            "data": {"dataset_ids": sorted({b["dataset_id"] for b in bars}), "bars": len(bars)},
        }
        f = {"symbol": symbol, "horizon": horizon, "data_cutoff": bars[-1]["d"], "last_close": bars[-1]["close"], "model": model_name,
             "p_up": round(p, 4), "exp_return": round(logret_to_simple(mu), 5), "q05": round(q05, 5), "q50": round(q50, 5),
             "q95": round(q95, 5), "vol": round(vol, 5), "skill_earned": earned, "backtest_id": bt["id"] if bt else None, "evidence": evidence}
        out = self.ledger.record(f) if record else f
        out = dict(out)
        out.update({
            "label": "Forecast (validated model)" if earned else "Unvalidated estimate: the model has not beaten the baseline out of sample",
            "price_range": {"low_5pct": round(bars[-1]["close"] * (1 + q05), 2), "median": round(bars[-1]["close"] * (1 + q50), 2),
                            "high_95pct": round(bars[-1]["close"] * (1 + q95), 2)},
            "downside_scenario": f"5% chance of {q05:+.1%} or worse", "upside_scenario": f"5% chance of {q95:+.1%} or better",
            "what_could_drive_it_up": self._drivers(symbol, +1), "what_could_drive_it_down": self._drivers(symbol, -1),
            "disclaimer": DISCLAIMER,
        })
        return out

    def _recent_sentiment(self, symbol: str, cutoff: str) -> dict:
        since = (date.fromisoformat(cutoff) - timedelta(days=7)).isoformat()
        arts = self.news.articles(symbol=symbol, since=since, until=(date.fromisoformat(cutoff) + timedelta(days=1)).isoformat())
        return {"articles_7d": len(arts), "avg_tone": round(M.mean([a["sentiment"] for a in arts]), 3) if arts else None,
                "note": "news tone is shown as context; it is not a model input until a backtest shows it helps"}

    def _drivers(self, symbol: str, sign: int) -> list[str]:
        sector = self.graph.sector_of(symbol)
        out = []
        if sector:
            for e in self.store.all("SELECT * FROM edges WHERE src=? AND rel='sensitive_to'", (f"sector:{sector}",)):
                if e["polarity"] == 0:
                    continue
                way = "rises" if e["polarity"] * sign > 0 else "falls"
                out.append(f"{self.graph.label(e['dst'])} {way} ({e['note']}; hypothesis)")
        out.append("company-specific news, results or guidance" if sign > 0 else "disappointing results, governance or regulatory issues")
        out.append("broad market moves (most stocks move with the index)")
        return out

    def ledger_score_for(self, symbol: str) -> str:
        rows = self.store.all("SELECT f.p_up, o.up FROM forecasts f JOIN forecast_outcomes o ON o.forecast_id=f.id WHERE f.symbol=?", (symbol,))
        if not rows:
            return "No resolved forecasts for this company yet: there is no track record."
        b = M.mean([(r["p_up"] - r["up"]) ** 2 for r in rows])
        return f"{len(rows)} resolved forecasts, Brier {b:.3f} (0.25 = coin flip)."

    def resolve_forecasts(self) -> dict:
        return self.ledger.resolve(lambda sym, after: self.history.bars(sym, after))

    # ---- screens and briefings ---------------------------------------------------------------
    def opportunities(self) -> dict:
        found = []
        eq = [r for r in self.history.instruments() if r["kind"] == "equity" and r["coverage"]]
        r6 = {}
        for r in eq:
            b = self.history.bars(r["symbol"])
            if len(b) >= 127:
                r6.setdefault(r["sector"], []).append(b[-1]["close"] / b[-127]["close"] - 1)
        for r in eq:
            b = self.history.bars(r["symbol"])
            for f in (S.unusual_volume(r["symbol"], b), S.breakout(r["symbol"], b),
                      S.fundamentals_vs_price(r["symbol"], self.history.fundamentals(r["symbol"], b[-1]["d"] if b else None), b,
                                              M.quantile(r6[r["sector"]], 0.5) if len(r6.get(r["sector"], [])) >= 3 else None)):
                if f and f["direction"] != "risk":
                    found.append(S.grade(f, len(b)))
        for c in self.news.stories(since_hours=72, min_relevance=0.5, limit=50):
            if c["status"] in ("verified_official", "corroborated") and c["symbols"]:
                for s in c["symbols"][:3]:
                    found.append(S.grade({"symbol": s, "kind": "news_catalyst", "as_of": c["last_seen"][:10], "significance": round(c["importance"], 3),
                                          "evidence": [f"{c['status'].replace('_', ' ')} story: {c['headline']}"], "direction": "up" if c["sentiment"] > 0 else "down",
                                          "story_id": c["id"]}, 260))
        found.sort(key=lambda f: -f["score"])
        return {"as_of": now_iso(), "findings": found[:40], "screened": len(eq),
                "note": "Leads for research, ranked by significance x evidence quality. A high score is not a prediction of profit.",
                "disclaimer": DISCLAIMER}

    def risks(self) -> dict:
        found = []
        for r in self.history.instruments():
            if r["kind"] == "equity" and r["coverage"]:
                b = self.history.bars(r["symbol"])
                found += [S.grade(f, len(b)) for f in S.risk_flags(r["symbol"], b)]
        for c in self.news.stories(since_hours=72, min_relevance=0.5, limit=50):
            if c["sentiment"] < -0.3 and c["symbols"]:
                for s in c["symbols"][:3]:
                    found.append(S.grade({"symbol": s, "kind": "news_catalyst", "as_of": c["last_seen"][:10], "significance": round(c["importance"], 3),
                                          "evidence": [f"{c['status'].replace('_', ' ')} negative story: {c['headline']}"], "direction": "risk",
                                          "story_id": c["id"]}, 260))
        found.sort(key=lambda f: -f["score"])
        return {"as_of": now_iso(), "findings": found[:40], "disclaimer": DISCLAIMER}

    def briefing(self, kind: str = "morning", region: str | None = None) -> dict:
        hours = {"morning": 18, "midday": 6, "evening": 12}.get(kind, 18)
        top = [s for s in self.news.stories(since_hours=hours, min_relevance=0.3, limit=60, region=region)]
        verified = [s for s in top if s["status"] in ("verified_official", "corroborated")][:8]
        unconfirmed = [s for s in top if s["status"] not in ("verified_official", "corroborated", "opinion")][:5]
        follows = {f["value"].upper() for f in self.news.follows()}
        yours = [s for s in top if set(s["symbols"]) & follows or {e["id"] for e in s["entities"]} & follows][:8]
        moves = []
        for r in self.history.instruments():
            if r["coverage"] and (r["symbol"] in follows or r["kind"] == "index"):
                b = self.history.bars(r["symbol"])
                if len(b) >= 2:
                    moves.append({"symbol": r["symbol"], "date": b[-1]["d"], "close": b[-1]["close"], "change": round(b[-1]["close"] / b[-2]["close"] - 1, 4)})
        sections = {
            "headline_developments": [_brief(s) for s in verified],
            "your_follows": [_brief(s) for s in yours],
            "unconfirmed_watch": [_brief(s) for s in unconfirmed],
            "market_moves": moves,
            "forecast_track_record": self.ledger.scoreboard().get("summary"),
            "upcoming": "No event calendar is connected yet.",
        }
        feeds = self.news.feeds()
        stale = [f["name"] for f in feeds if f["enabled"] and f["last_status"] not in (None, "ok")]
        return {"kind": kind, "generated_at": now_iso(), "window_hours": hours, "sections": sections,
                "source_health": {"enabled_feeds": sum(f["enabled"] for f in feeds), "failing": stale,
                                  "last_refresh": max((f["last_fetch"] or "" for f in feeds), default="") or None},
                "credit": GDELT_CREDIT, "disclaimer": DISCLAIMER}

    # ---- analysis ----------------------------------------------------------------------------
    def company(self, symbol: str) -> dict:
        return company_report(self, symbol)

    def why(self, symbol: str, day: str | None = None) -> dict:
        return why_moved(self, symbol, day)

    def story_impact(self, story_id: str) -> dict:
        r = self.impact.analyse(self.news.story(story_id))
        r["disclaimer"] = DISCLAIMER
        return r

    def sector_outlook(self, months: int = 6) -> dict:
        """Which sectors have the most supportive evidence right now: recent verified driver
        events through hypothesis edges, sector momentum and breadth. Descriptive, not a forecast."""
        score: dict[str, dict] = {}
        since_h = 24 * 30
        for c in self.news.stories(since_hours=since_h, min_relevance=0.3, limit=300):
            if c["status"] not in ("verified_official", "corroborated"):
                continue
            for d in c["event_types"]:
                if not d["direction"]:
                    continue
                for e in self.store.all("SELECT * FROM edges WHERE dst=? AND rel='sensitive_to'", (f"driver:{d['driver']}",)):
                    s = e["src"].split(":", 1)[1]
                    r = score.setdefault(s, {"sector": s, "label": self.graph.label(e["src"]), "news_score": 0.0, "drivers": []})
                    r["news_score"] += d["direction"] * e["polarity"] * c["importance"]
                    r["drivers"].append(f"{c['headline']} ({self.graph.label(e['dst'])} {'up' if d['direction'] > 0 else 'down'}; {e['note']})")
        for sec in {r["sector"] for r in self.history.instruments() if r["kind"] == "equity"}:
            mem = [self.history.bars(s) for s in self.graph.sector_members(sec)]
            mem = [b for b in mem if len(b) >= 127]
            if not mem:
                continue
            r = score.setdefault(sec, {"sector": sec, "label": self.graph.label(f"sector:{sec}"), "news_score": 0.0, "drivers": []})
            r6 = [b[-1]["close"] / b[-127]["close"] - 1 for b in mem]
            r["momentum_6m_median"] = round(M.quantile(r6, 0.5), 4)
            r["breadth_above_200d"] = round(M.mean([1.0 if b[-1]["close"] > M.mean([x["close"] for x in b[-200:]]) else 0.0 for b in mem]), 2)
        rows = sorted(score.values(), key=lambda r: -(r["news_score"] + 2 * r.get("momentum_6m_median", 0)))
        for r in rows:
            r["news_score"] = round(r["news_score"], 3)
            r["drivers"] = r["drivers"][:5]
        return {"horizon_months": months, "sectors": rows,
                "method": "Supportive verified news through commonly cited sector sensitivities, plus 6-month momentum and breadth of stored members.",
                "limits": "This ranks current evidence; it is not a validated six-month forecast. No sector model has been backtested yet.",
                "disclaimer": DISCLAIMER}

    # ---- consent / export --------------------------------------------------------------------
    def export_personal(self) -> dict:
        return {"follows": self.news.follows(), "custom_feeds": [f for f in self.news.feeds() if not f["builtin"]],
                "user_edges": self.graph.s.all("SELECT * FROM edges WHERE basis='user'"),
                "forecast_ledger": self.ledger.list(limit=100000)}

    def delete_personal(self) -> dict:
        """Deletes what reflects you: follows, custom feeds and your own graph edges. The forecast
        ledger is kept (it is append-only by design and holds no personal data)."""
        n = self.store.run("DELETE FROM follows")
        n += self.store.run("DELETE FROM feeds WHERE builtin=0")
        n += self.store.run("DELETE FROM edges WHERE basis='user'")
        return {"deleted": n, "kept": "forecast ledger (append-only, no personal data), public news and market data"}

    def eval_metrics(self) -> list[dict]:
        sb = self.ledger.scoreboard()
        if not sb.get("resolved"):
            return [{"metric": "forecasts_recorded", "value": sb["forecasts"], "n": sb["forecasts"], "higher_is_better": True}]
        return [{"metric": "brier", "value": sb["brier"], "n": sb["resolved"], "higher_is_better": False},
                {"metric": "ece", "value": sb["ece"], "n": sb["resolved"], "higher_is_better": False},
                {"metric": "directional_accuracy", "value": sb["directional_accuracy"], "n": sb["resolved"], "higher_is_better": True},
                {"metric": "range_coverage_90", "value": sb["range_coverage_90"], "n": sb["resolved"], "higher_is_better": True}]


def _brief(s: dict) -> dict:
    return {"id": s["id"], "headline": s["headline"], "status": s["status"], "sources": s["n_owners"], "topics": s["topics"],
            "symbols": s["symbols"], "first_seen": s["first_seen"], "conflicts": s["conflicts"]}


class MarketScheduler:
    """Optional background refresh (off by default: bandwidth is limited). When on, it refreshes
    news every N minutes and resolves due forecasts; it never fetches prices or downloads models."""

    def __init__(self, svc: MarketService) -> None:
        import threading
        self.svc, self._stop, self._thread = svc, threading.Event(), None
        self.last: dict | None = None

    def minutes(self) -> int:
        return int(self.svc.store.meta("auto_refresh_minutes") or 0)

    def set_minutes(self, m: int) -> int:
        if m and not 15 <= m <= 1440:
            raise ValueError("refresh interval must be 0 (off) or 15 to 1440 minutes")
        self.svc.store.meta("auto_refresh_minutes", str(int(m)))
        return m

    def start(self) -> None:
        import threading
        if self._thread:
            return
        self._thread = threading.Thread(target=self._loop, name="market-refresh", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        import logging
        while not self._stop.wait(60):
            m = self.minutes()
            if not m:
                continue
            last = self.svc.store.meta("last_auto_refresh") or ""
            if last and (date.fromisoformat(last[:10]) == date.today()) and _mins_since(last) < m:
                continue
            try:
                self.last = self.svc.news.refresh()
                self.svc.resolve_forecasts()
            except Exception:  # noqa: BLE001 - background job must never crash the backend
                logging.getLogger("aura.market").exception("market refresh failed")
            self.svc.store.meta("last_auto_refresh", now_iso())


def _mins_since(iso: str) -> float:
    from datetime import datetime, timezone
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 60
