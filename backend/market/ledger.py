"""Permanent forecast ledger.

Every forecast is written before its outcome is known, with the data cut-off, model, backtest
reference and evidence. Rows are append-only (SQLite triggers refuse UPDATE and DELETE) and
hash-chained (each row's SHA-256 covers the previous row's hash), so any later edit of history is
detectable by `verify_chain`. Outcomes are recorded in a separate append-only table once the
target trading day's close is stored."""
from __future__ import annotations

import hashlib
import json

from backend.market import mathx as M
from backend.market.backtest import calibration
from backend.market.store import MarketStore, dumps, new_id, now_iso

GENESIS = "0" * 64
HASHED = ["id", "created_at", "symbol", "horizon", "data_cutoff", "last_close", "model", "p_up", "exp_return", "q05", "q50",
          "q95", "vol", "skill_earned", "backtest_id", "evidence", "prev_hash"]


def _hash(rec: dict) -> str:
    payload = {k: rec[k] for k in HASHED}
    if not isinstance(payload["evidence"], str):
        payload["evidence"] = dumps(payload["evidence"])
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _ev(v):
    return json.loads(v) if isinstance(v, str) else v


class Ledger:
    def __init__(self, store: MarketStore) -> None:
        self.s = store

    def record(self, f: dict) -> dict:
        with self.s.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            last = c.execute("SELECT hash FROM forecasts ORDER BY seq DESC LIMIT 1").fetchone()
            rec = {"id": new_id("fc"), "created_at": now_iso(), "prev_hash": last[0] if last else GENESIS,
                   "evidence": dumps(f.get("evidence", {})), **{k: f[k] for k in
                   ("symbol", "horizon", "data_cutoff", "last_close", "model", "p_up", "exp_return", "q05", "q50", "q95", "vol")},
                   "skill_earned": int(bool(f.get("skill_earned"))), "backtest_id": f.get("backtest_id")}
            rec["hash"] = _hash(rec)
            cols = ",".join(rec)
            c.execute(f"INSERT INTO forecasts({cols}) VALUES({','.join('?' * len(rec))})", list(rec.values()))
        return self.get(rec["id"])

    def get(self, fid: str) -> dict:
        r = self.s.one("SELECT f.*, o.outcome_date, o.actual_close, o.actual_return, o.up, o.in_range, o.resolved_at "
                       "FROM forecasts f LEFT JOIN forecast_outcomes o ON o.forecast_id=f.id WHERE f.id=?", (fid,))
        if not r:
            raise ValueError("forecast not found")
        r["evidence"] = _ev(r["evidence"])
        return r

    def list(self, symbol: str | None = None, limit: int = 200) -> list[dict]:
        sql = ("SELECT f.*, o.outcome_date, o.actual_close, o.actual_return, o.up, o.in_range FROM forecasts f "
               "LEFT JOIN forecast_outcomes o ON o.forecast_id=f.id")
        args: list = []
        if symbol:
            sql += " WHERE f.symbol=?"
            args.append(symbol)
        rows = self.s.all(sql + " ORDER BY f.seq DESC LIMIT ?", args + [limit])
        for r in rows:
            r["evidence"] = _ev(r["evidence"])
        return rows

    def resolve(self, bars_for) -> dict:
        """bars_for(symbol, after_date) -> list of bars after the cut-off, ascending."""
        open_ = self.s.all("SELECT f.* FROM forecasts f LEFT JOIN forecast_outcomes o ON o.forecast_id=f.id "
                           "WHERE o.forecast_id IS NULL ORDER BY f.seq")
        done = []
        for f in open_:
            after = [b for b in bars_for(f["symbol"], f["data_cutoff"]) if b["d"] > f["data_cutoff"]]
            if len(after) < f["horizon"]:
                continue
            b = after[f["horizon"] - 1]
            ret = b["close"] / f["last_close"] - 1
            self.s.run("INSERT INTO forecast_outcomes VALUES(?,?,?,?,?,?,?)",
                       (f["id"], now_iso(), b["d"], b["close"], ret, int(ret > 0), int(f["q05"] <= ret <= f["q95"])))
            done.append(f["id"])
        return {"resolved": len(done), "still_open": len(open_) - len(done), "ids": done}

    def verify_chain(self) -> dict:
        prev, n = GENESIS, 0
        for r in self.s.all("SELECT * FROM forecasts ORDER BY seq"):
            if r["prev_hash"] != prev or _hash(r) != r["hash"]:
                return {"ok": False, "broken_at": r["id"], "checked": n}
            prev, n = r["hash"], n + 1
        return {"ok": True, "checked": n, "head": prev}

    def scoreboard(self) -> dict:
        rows = self.s.all("SELECT f.symbol, f.horizon, f.model, f.p_up, f.skill_earned, o.actual_return, o.up, o.in_range "
                          "FROM forecasts f JOIN forecast_outcomes o ON o.forecast_id=f.id")
        total = self.s.one("SELECT COUNT(*) n FROM forecasts")["n"]  # type: ignore[index]
        out = {"forecasts": total, "resolved": len(rows), "chain": self.verify_chain()}
        if not rows:
            out["summary"] = "No forecast has reached its target date yet, so there is no track record."
            return out
        recs = [{"p": r["p_up"], "y": 1.0 if r["up"] else -1.0} for r in rows]
        cal, ece = calibration(recs)
        out.update({
            "brier": round(M.mean([(r["p_up"] - r["up"]) ** 2 for r in rows]), 5),
            "climatology_brier": round(M.mean([(0.5 - r["up"]) ** 2 for r in rows]), 5),
            "directional_accuracy": round(M.mean([1.0 if (r["p_up"] > 0.5) == bool(r["up"]) else 0.0 for r in rows]), 4),
            "range_coverage_90": round(M.mean([float(r["in_range"]) for r in rows]), 4), "calibration": cal, "ece": ece,
            "by_horizon": {h: {"n": len(s), "brier": round(M.mean([(r["p_up"] - r["up"]) ** 2 for r in s]), 5)}
                           for h in sorted({r["horizon"] for r in rows}) for s in [[r for r in rows if r["horizon"] == h]]},
        })
        out["summary"] = (f"{len(rows)} forecasts resolved. Brier {out['brier']} (a coin flip scores {out['climatology_brier']}); "
                          f"the 90% ranges contained the outcome {out['range_coverage_90']:.0%} of the time.")
        if len(rows) < 50:
            out["summary"] += " Fewer than 50 outcomes: too few to judge calibration."
        return out
