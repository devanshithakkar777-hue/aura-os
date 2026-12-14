from __future__ import annotations

import json
import logging
from typing import Any, Callable

from backend.memory.store import Database, new_id, now_iso

log = logging.getLogger("aura.evals")


class EvalStore:
    def __init__(self, db: Database) -> None:
        self.db = db
        self._providers: dict[str, Callable[[], list[dict]]] = {}

    def record(self, suite: str, metric: str, value: float, n: int = 0, label: str = "",
               higher_is_better: bool = True, detail: dict | None = None) -> dict:
        row = {"id": new_id("evr"), "suite": suite, "metric": metric, "value": float(value), "n": int(n),
               "label": label[:80], "higher_is_better": 1 if higher_is_better else 0, "recorded_at": now_iso(),
               "detail": json.dumps(detail or {})}
        self.db._insert("eval_results", row)
        return row

    def series(self, suite: str, metric: str, limit: int = 100) -> list[dict]:
        return self.db._all("SELECT * FROM eval_results WHERE suite = ? AND metric = ? ORDER BY recorded_at, rowid "
                            "LIMIT ?", (suite, metric, limit))

    def register_provider(self, suite: str, fn: Callable[[], list[dict]]) -> None:
        self._providers[suite] = fn

    def mission_metrics(self) -> list[dict]:
        rows = self.db._all("SELECT status, COUNT(*) AS n FROM missions WHERE status IN "
                            "('completed','partial','blocked','failed','cancelled') GROUP BY status")
        total = sum(r["n"] for r in rows)
        done = sum(r["n"] for r in rows if r["status"] == "completed")
        return [{"metric": "success_rate", "value": round(done / total, 3) if total else 0.0, "n": total,
                 "higher_is_better": True}]

    def dashboard(self) -> dict[str, Any]:
        rows = self.db._all("SELECT * FROM eval_results ORDER BY recorded_at, rowid")
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            m = out.setdefault(r["suite"], {}).setdefault(r["metric"], {"history": []})
            m["history"].append({"value": r["value"], "n": r["n"], "label": r["label"], "at": r["recorded_at"]})
            m["higher_is_better"] = bool(r["higher_is_better"])
        live = {"missions": self.mission_metrics}
        live.update(self._providers)
        for suite, fn in live.items():
            try:
                for x in fn() or []:
                    m = out.setdefault(suite, {}).setdefault(x["metric"], {"history": []})
                    m["live"] = {"value": x["value"], "n": x.get("n", 0)}
                    m["higher_is_better"] = bool(x.get("higher_is_better", True))
            except Exception as exc:  # noqa: BLE001  (one broken provider must not break the dashboard)
                log.warning("eval provider %s failed: %s", suite, exc)
                out.setdefault(suite, {})["_error"] = {"history": [], "error": str(exc)[:200]}
        for suite in out.values():
            for name, m in suite.items():
                h = m.get("history", [])
                m["latest"] = h[-1]["value"] if h else m.get("live", {}).get("value")
                m["previous"] = h[-2]["value"] if len(h) >= 2 else None
                if m["latest"] is not None and m["previous"] is not None:
                    better = (m["latest"] - m["previous"]) * (1 if m.get("higher_is_better", True) else -1)
                    m["trend"] = "better" if better > 0 else "worse" if better < 0 else "same"
                else:
                    m["trend"] = None
        return out
