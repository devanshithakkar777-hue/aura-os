"""market.db: news, market data, relationship graph, backtests and the append-only forecast ledger."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS feeds(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE, kind TEXT NOT NULL DEFAULT 'rss',
  owner TEXT NOT NULL, tier TEXT NOT NULL, region TEXT NOT NULL DEFAULT 'global', topics TEXT NOT NULL DEFAULT '[]',
  enabled INTEGER NOT NULL DEFAULT 1, licence TEXT NOT NULL DEFAULT '', builtin INTEGER NOT NULL DEFAULT 0,
  last_fetch TEXT, last_status TEXT, last_count INTEGER);
CREATE TABLE IF NOT EXISTS articles(
  id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE, title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '',
  source_name TEXT NOT NULL, domain TEXT NOT NULL, owner TEXT NOT NULL, tier TEXT NOT NULL, feed_id TEXT,
  published_at TEXT, fetched_at TEXT NOT NULL, region TEXT, topics TEXT NOT NULL DEFAULT '[]',
  entities TEXT NOT NULL DEFAULT '[]', symbols TEXT NOT NULL DEFAULT '[]', sentiment REAL NOT NULL DEFAULT 0,
  claim_type TEXT NOT NULL DEFAULT 'report', importance REAL NOT NULL DEFAULT 0, relevance REAL NOT NULL DEFAULT 0,
  cluster_id TEXT, fingerprint TEXT NOT NULL, syndicated_of TEXT);
CREATE INDEX IF NOT EXISTS ix_articles_pub ON articles(published_at);
CREATE INDEX IF NOT EXISTS ix_articles_cluster ON articles(cluster_id);
CREATE TABLE IF NOT EXISTS clusters(
  id TEXT PRIMARY KEY, headline TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  n_articles INTEGER NOT NULL DEFAULT 0, n_owners INTEGER NOT NULL DEFAULT 0, has_official INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'single_source', topics TEXT NOT NULL DEFAULT '[]', entities TEXT NOT NULL DEFAULT '[]',
  symbols TEXT NOT NULL DEFAULT '[]', event_types TEXT NOT NULL DEFAULT '[]', sentiment REAL NOT NULL DEFAULT 0,
  importance REAL NOT NULL DEFAULT 0, relevance REAL NOT NULL DEFAULT 0, conflicts TEXT NOT NULL DEFAULT '[]',
  evidence TEXT NOT NULL DEFAULT '[]', claim_id TEXT);
CREATE TABLE IF NOT EXISTS follows(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, value TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(kind, value));
CREATE TABLE IF NOT EXISTS instruments(
  symbol TEXT PRIMARY KEY, name TEXT NOT NULL, exchange TEXT NOT NULL, country TEXT NOT NULL, currency TEXT NOT NULL,
  sector TEXT NOT NULL DEFAULT '', industry TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'equity',
  aliases TEXT NOT NULL DEFAULT '[]', benchmark TEXT NOT NULL DEFAULT '', listed_from TEXT, delisted_on TEXT);
CREATE TABLE IF NOT EXISTS bars(
  symbol TEXT NOT NULL, d TEXT NOT NULL, open REAL, high REAL, low REAL, close REAL NOT NULL, volume REAL,
  dataset_id TEXT NOT NULL, PRIMARY KEY(symbol, d));
CREATE TABLE IF NOT EXISTS datasets(
  id TEXT PRIMARY KEY, symbol TEXT NOT NULL, provider TEXT NOT NULL, fetched_at TEXT NOT NULL, first_d TEXT,
  last_d TEXT, n_rows INTEGER NOT NULL, sha256 TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS bar_revisions(
  symbol TEXT NOT NULL, d TEXT NOT NULL, old_close REAL NOT NULL, new_close REAL NOT NULL, old_dataset TEXT NOT NULL,
  new_dataset TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fundamentals(
  symbol TEXT NOT NULL, period_end TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL, filed_at TEXT, PRIMARY KEY(symbol, period_end, metric, source));
CREATE TABLE IF NOT EXISTS edges(
  id TEXT PRIMARY KEY, src TEXT NOT NULL, dst TEXT NOT NULL, rel TEXT NOT NULL, polarity REAL NOT NULL DEFAULT 0,
  basis TEXT NOT NULL DEFAULT 'curated', note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, UNIQUE(src, dst, rel));
CREATE TABLE IF NOT EXISTS backtests(
  id TEXT PRIMARY KEY, created_at TEXT NOT NULL, symbol TEXT NOT NULL, horizon INTEGER NOT NULL,
  dataset_ids TEXT NOT NULL, config TEXT NOT NULL, results TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecasts(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, symbol TEXT NOT NULL,
  horizon INTEGER NOT NULL, data_cutoff TEXT NOT NULL, last_close REAL NOT NULL, model TEXT NOT NULL,
  p_up REAL NOT NULL, exp_return REAL NOT NULL, q05 REAL NOT NULL, q50 REAL NOT NULL, q95 REAL NOT NULL,
  vol REAL NOT NULL, skill_earned INTEGER NOT NULL, backtest_id TEXT, evidence TEXT NOT NULL,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecast_outcomes(
  forecast_id TEXT PRIMARY KEY REFERENCES forecasts(id), resolved_at TEXT NOT NULL, outcome_date TEXT NOT NULL,
  actual_close REAL NOT NULL, actual_return REAL NOT NULL, up INTEGER NOT NULL, in_range INTEGER NOT NULL);
CREATE TRIGGER IF NOT EXISTS forecasts_no_update BEFORE UPDATE ON forecasts
  BEGIN SELECT RAISE(ABORT, 'forecast ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS forecasts_no_delete BEFORE DELETE ON forecasts
  BEGIN SELECT RAISE(ABORT, 'forecast ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON forecast_outcomes
  BEGIN SELECT RAISE(ABORT, 'forecast outcomes are append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_delete BEFORE DELETE ON forecast_outcomes
  BEGIN SELECT RAISE(ABORT, 'forecast outcomes are append-only'); END;
"""

JSON_COLS = {"topics", "entities", "symbols", "event_types", "conflicts", "evidence", "aliases", "config",
             "results", "dataset_ids"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    out = dict(r)
    for k in JSON_COLS & out.keys():
        try:
            out[k] = json.loads(out[k]) if out[k] else ([] if k not in ("config", "results") else {})
        except (TypeError, json.JSONDecodeError):
            pass
    return out


def dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


class MarketStore:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def all(self, sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
        with self.connect() as c:
            return [row(r) for r in c.execute(sql, args).fetchall()]  # type: ignore[misc]

    def one(self, sql: str, args: tuple | list = ()) -> dict[str, Any] | None:
        with self.connect() as c:
            return row(c.execute(sql, args).fetchone())

    def run(self, sql: str, args: tuple | list = ()) -> int:
        with self.connect() as c:
            return c.execute(sql, args).rowcount

    def many(self, sql: str, rows: list[tuple]) -> None:
        with self.connect() as c:
            c.executemany(sql, rows)

    def meta(self, k: str, v: str | None = None) -> str | None:
        if v is not None:
            self.run("INSERT INTO meta(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", (k, v))
            return v
        r = self.one("SELECT v FROM meta WHERE k = ?", (k,))
        return r["v"] if r else None
