from __future__ import annotations

import sqlite3

import pytest

from backend.market import feeds as F
from backend.market import newsproc as P
from backend.market import features as Fe
from backend.market.backtest import walk_forward
from backend.market.impact import detect_event_types
from backend.market.net import NetError, check_public
from backend.market.providers import ProviderError, parse_csv
from backend.market.service import MarketService
from tests.market import fixtures as X


@pytest.fixture
def svc(tmp_path):
    fetch = X.fake_fetch({"rbi.org.in": (200, X.RBI), "economictimes": (200, X.ET), "livemint": (200, X.MINT),
                          "api.gdeltproject.org": (200, X.GDELT)})
    s = MarketService(tmp_path / "market.db", fetch=fetch)
    return s


def only(s: MarketService, ids: list[str]):
    for f in s.news.feeds():
        s.news.set_enabled(f["id"], f["id"] in ids)


# ---- parsing and processing -------------------------------------------------------------------
def test_parse_rss_atom_gdelt():
    items = F.parse_feed(X.ET, "ET")
    assert len(items) == 4 and items[0].published_at and items[0].domain == "economictimes.indiatimes.com"
    a = F.parse_feed(X.atom([("Fed holds rates", "https://www.federalreserve.gov/x", 1)]))
    assert a[0].url == "https://www.federalreserve.gov/x"
    g = F.parse_gdelt(__import__("json").loads(X.GDELT))
    assert g[0].domain == "business-standard.com" and g[0].published_at


def test_feed_rejects_entities_and_garbage():
    with pytest.raises(ValueError):
        F.parse_feed('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>')
    with pytest.raises(ValueError):
        F.parse_feed("<html>not a feed")


def test_canonical_url_strips_tracking_and_amp():
    assert F.canonical_url("http://www.example.com/a/amp/?utm_source=x&id=3#f") == "https://example.com/a?id=3"


def test_owner_and_tier():
    assert F.owner_and_tier("www.rbi.org.in") == ("Reserve Bank of India", "official")
    assert F.owner_and_tier("hindustantimes.com")[0] == F.owner_and_tier("livemint.com")[0] == "HT Media"
    assert F.owner_and_tier("random-blog.net") == ("random-blog.net", "other")


def test_tagging_rules():
    t = P.tag("Sensex jumps after RBI repo rate decision", "", "established")
    assert "central_banks" in t.topics and t.sentiment > 0 and t.relevance >= 0.9
    assert P.tag("Opinion: why markets are wrong", "", "established").claim_type == "opinion"
    assert P.tag("Infosys reportedly in talks to buy firm", "", "established").claim_type == "rumour"
    assert P.tag("Profit does not fall at Wipro", "", "other").sentiment > 0  # negation flips
    ents, syms = P.extract_entities("Tata Consultancy and HDFC Bank shares in Mumbai; ITC rallies")
    assert {"TCS", "HDFCBANK", "ITC"} <= set(syms) and any(e["id"] == "IN" for e in ents)
    assert "ITC" not in P.extract_entities("the itc of something")[1]  # ticker needs upper case


def test_event_detection_direction():
    ev = {e["driver"]: e["direction"] for e in detect_event_types("Crude oil prices surge as OPEC cuts output.")}
    assert ev["crude_oil"] == 1
    ev = {e["driver"]: e["direction"] for e in detect_event_types("Rupee weakens to record low against dollar.")}
    assert ev["inr_usd"] == 1
    ev = {e["driver"]: e["direction"] for e in detect_event_types("RBI cuts repo rate by 25 basis points.")}
    assert ev["interest_rates_in"] == -1


# ---- ingestion, dedupe, verification ----------------------------------------------------------
def test_refresh_dedupes_clusters_and_verifies(svc):
    only(svc, ["rbi_press", "et_markets", "mint_markets", "gdelt_india_markets"])
    rep = svc.news.refresh()
    assert all(f["status"] == "ok" for f in rep["feeds"]), rep
    assert rep["duplicates"] >= 1  # same Business Standard URL with a tracking parameter
    again = svc.news.refresh()
    assert again["new_articles"] == 0
    stories = svc.news.stories(since_hours=72)
    oil = next(s for s in stories if "Crude" in s["headline"])
    # ET + Mint (HT Media) + Business Standard; the Hindustan Times copy is the same group as Mint
    assert oil["status"] == "corroborated" and oil["n_owners"] == 3
    assert any(e["driver"] == "crude_oil" and e["direction"] == 1 for e in oil["event_types"])
    rbi = next(s for s in stories if "repo rate" in s["headline"].lower())
    assert rbi["status"] == "verified_official"
    assert next(s for s in stories if s["headline"].startswith("Opinion"))["status"] == "opinion"
    assert next(s for s in stories if "Infosys" in s["headline"])["status"] == "rumour"


def test_failing_feed_is_reported_not_silent(tmp_path):
    s = MarketService(tmp_path / "m.db", fetch=X.fake_fetch({"economictimes": (403, "")}))
    only(s, ["et_markets", "bbc_world"])
    import backend.market.net as N
    N.SLEEP = lambda _s: None
    rep = s.news.refresh()
    st = {f["id"]: f["status"] for f in rep["feeds"]}
    assert "paywall" in st["et_markets"] and "no connection" in st["bbc_world"]


def test_verify_story_inspects_original_pages(tmp_path):
    page = '<html><meta property="article:published_time" content="2026-12-09T08:00:00Z"><meta property="og:title" content="Crude"></html>'
    fetch = X.fake_fetch({"economictimes.indiatimes.com/markets/oil": (200, page), "livemint.com/market": (402, ""),
                          "economictimes": (200, X.ET), "livemint": (200, X.MINT)})
    s = MarketService(tmp_path / "m.db", fetch=fetch)
    only(s, ["et_markets", "mint_markets"])
    s.news.refresh()
    oil = next(x for x in s.news.stories(since_hours=72) if "Crude" in x["headline"])
    v = s.news.verify_story(oil["id"])
    insp = {i["owner"]: i for i in v["evidence"]["inspected"]}
    assert insp["HT Media"]["access"] == "not_accessible"  # paywall recorded, not bypassed
    assert any(i["access"] == "ok" and i["published_at_page"] for i in insp.values())


def test_follows_raise_importance(svc):
    only(svc, ["et_markets"])
    svc.news.follow("company", "INFY")
    svc.news.refresh()
    infy = next(s for s in svc.news.stories(since_hours=72) if "Infosys" in s["headline"])
    assert "INFY" in infy["symbols"]
    assert svc.news.stories(entity="INFY")[0]["id"] == infy["id"]


def test_net_refuses_private_and_plain_http():
    with pytest.raises(NetError):
        check_public("http://example.com/")
    with pytest.raises(NetError):
        check_public("https://127.0.0.1/")


# ---- market data ------------------------------------------------------------------------------
def test_csv_formats():
    bars, note = parse_csv("Date ,OPEN ,HIGH ,LOW ,PREV. CLOSE ,ltp ,close ,vwap ,VOLUME \n09-Dec-2026,1,2,0.5,1,1.5,1.4,1.2,\"1,000\"\n")
    assert bars[0].d == "2026-12-09" and bars[0].close == 1.4 and bars[0].volume == 1000
    bars, note = parse_csv("Date,Open,High,Low,Close,Adj Close,Volume\n2026-01-02,1,1,1,10,9.5,5\n")
    assert bars[0].close == 9.5 and note == "adjusted close"
    with pytest.raises(ProviderError):
        parse_csv("foo,bar\n1,2\n")


def test_import_versioning_and_revisions(svc):
    b = X.random_walk(300)
    r1 = svc.history.import_csv("INFY", X.to_csv(b))
    assert r1["rows"] == 300 and len(r1["sha256"]) == 64
    b[10]["close"] *= 1.1
    r2 = svc.history.import_csv("INFY", X.to_csv(b))
    assert r2["revised_past_bars"] == 1 and svc.history.revisions("INFY")[0]["old_dataset"] == r1["dataset_id"]
    st = svc.history.stats("INFY")
    assert st["available"] and st["trading_days"] == 300 and st["max_drawdown"] <= 0


def test_provider_needs_key(svc):
    with pytest.raises(ProviderError, match="API key"):
        svc.fetch_prices("AAPL", "stooq")
    assert {p["name"] for p in svc.provider_status()} == {"csv", "stooq", "twelvedata"}


def test_point_in_time_fundamentals(svc):
    csv = "symbol,period_end,metric,value,filed_at\n" + "\n".join(
        f"TCS,{y}-{m:02d}-28,revenue,{100 + i * 5},{y}-{m + 1 if m < 12 else 12:02d}-28" for i, (y, m) in enumerate(
            [(2025, 3), (2025, 6), (2025, 9), (2025, 12), (2026, 3), (2026, 6)]))
    svc.history.import_fundamentals_csv(csv)
    full = svc.history.fundamentals("TCS")
    assert full["metrics"]["revenue"]["points"] == 6 and full["metrics"]["revenue"]["yoy_growth"] > 0
    early = svc.history.fundamentals("TCS", as_of="2025-08-01")
    assert early["metrics"]["revenue"]["points"] == 2  # later filings are invisible as of that date


def test_analogues_never_use_overlapping_present(svc):
    svc.history.import_csv("INFY", X.to_csv(X.random_walk(900, seed=3)))
    a = svc.history.analogues("INFY", window=40, forward=10)
    assert a["available"] and all(m["end"] < a["as_of"] for m in a["analogues"])
    assert "base rate" in a["caveat"]


# ---- forecasting ------------------------------------------------------------------------------
def test_features_have_no_lookahead():
    b = X.random_walk(400)
    closes, vols = [x["close"] for x in b], [x["volume"] for x in b]
    before = Fe.features_at(closes, vols, 300)
    closes2 = closes[:301] + [c * 3 for c in closes[301:]]
    assert Fe.features_at(closes2, vols, 300) == before


def test_random_walk_shows_no_skill():
    r = walk_forward(X.random_walk(1300, seed=11), horizon=5)
    assert r["available"] and r["skill_earned"] is False and "No demonstrated skill" in r["verdict"]
    t = r["test"][r["chosen_model"]]
    assert {"brier", "directional_accuracy", "precision_up", "recall_up", "mae", "rmse", "calibration", "ece",
            "strategy", "regimes"} <= set(t)
    assert t["strategy"]["max_drawdown"] <= 0


def test_learnable_pattern_is_detected():
    r = walk_forward(X.predictable(1500), horizon=1)
    assert r["skill_earned"] is True, r["brier_improvement_vs_climatology"]


def test_walk_forward_predictions_do_not_depend_on_future():
    b = X.random_walk(900, seed=5)
    r1 = walk_forward(b, horizon=5, min_train=300)
    b2 = [dict(x) for x in b]
    for x in b2[-50:]:
        x["close"] *= 2
    r2 = walk_forward(b2, horizon=5, min_train=300)
    assert r1["validation_brier"] == r2["validation_brier"]  # validation period ends long before the change


def test_forecast_ledger_append_only_and_resolution(svc):
    bars = X.random_walk(1000, seed=8)
    svc.history.import_csv("INFY", X.to_csv(bars[:900]))
    f = svc.forecast("INFY", 5)
    assert f["horizon"] == 5 and 0 < f["p_up"] < 1 and f["q05"] < f["q50"] < f["q95"]
    assert "Unvalidated" in f["label"] and "investment advice" in f["disclaimer"]
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        svc.store.run("UPDATE forecasts SET p_up = 0.99")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        svc.store.run("DELETE FROM forecasts")
    assert svc.resolve_forecasts()["resolved"] == 0  # outcome not known yet
    svc.history.import_csv("INFY", X.to_csv(bars))
    assert svc.resolve_forecasts()["resolved"] == 1
    sb = svc.ledger.scoreboard()
    assert sb["resolved"] == 1 and sb["chain"]["ok"] and "too few" in sb["summary"]


def test_ledger_tampering_is_detected(svc):
    svc.history.import_csv("INFY", X.to_csv(X.random_walk(900, seed=9)))
    svc.forecast("INFY", 5)
    svc.forecast("INFY", 21)
    assert svc.ledger.verify_chain() == {"ok": True, "checked": 2, "head": svc.ledger.list()[0]["hash"]}
    with svc.store.connect() as c:
        c.execute("DROP TRIGGER forecasts_no_update")
        c.execute("UPDATE forecasts SET p_up = 0.99 WHERE seq = 1")
    assert svc.ledger.verify_chain()["ok"] is False


def test_not_enough_history_is_honest(svc):
    svc.history.import_csv("INFY", X.to_csv(X.random_walk(100)))
    assert svc.forecast("INFY", 21)["available"] is False


# ---- event-to-market, screens, analysis -------------------------------------------------------
def test_oil_shock_impact(svc):
    only(svc, ["et_markets", "mint_markets", "gdelt_india_markets"])
    svc.news.refresh()
    oil = next(s for s in svc.news.stories(since_hours=72) if "Crude" in s["headline"])
    r = svc.story_impact(oil["id"])
    hurt = {x["symbol"] for x in r["negatively_affected"]}
    helped = {x["symbol"] for x in r["beneficiaries"]}
    assert "ASIANPAINT" in hurt and {"ONGC", "RELIANCE"} & helped
    assert any("hypotheses" in u for u in r["uncertainties"]) and any("No comparable past events" in u for u in r["uncertainties"])
    assert len(r["scenarios"]) == 3


def test_why_moved_without_news_says_so(svc):
    svc.history.import_csv("NIFTY50", X.to_csv(X.random_walk(300, seed=1)))
    svc.history.import_csv("TCS", X.to_csv(X.random_walk(300, seed=4)))
    w = svc.why("TCS")
    assert w["available"] and "benchmark_change" in w and w["conclusion"].startswith("No company or sector news")


def test_company_report_roles_and_synthesis(svc):
    svc.history.import_csv("TCS", X.to_csv(X.random_walk(700, seed=4)))
    r = svc.company("TCS")
    roles = {f["role"] for f in r["findings"]}
    assert {"financial_data", "technical", "fundamental", "sentiment", "corporate", "validation", "risk"} <= roles
    assert r["synthesis"]["role"] == "synthesis" and any("Unknown" in e for e in r["synthesis"]["evidence"])


def test_screens_and_briefing(svc):
    b = X.random_walk(400, seed=6)
    b[-1]["volume"] = 20_000_000
    svc.history.import_csv("SBIN", X.to_csv(b))
    svc.news.follow("company", "INFY")
    only(svc, ["rbi_press", "et_markets"])
    svc.news.refresh()
    op = svc.opportunities()
    assert any(f["kind"] == "unusual_volume" and f["symbol"] == "SBIN" for f in op["findings"])
    assert all("evidence_quality" in f and f["uncertainty"] for f in op["findings"])
    br = svc.briefing("morning")
    assert br["sections"]["headline_developments"] and br["sections"]["your_follows"]
    assert br["sections"]["unconfirmed_watch"] and "investment advice" in br["disclaimer"]
    assert svc.sector_outlook()["limits"].startswith("This ranks current evidence")


def test_import_folder_nse_bse_and_index_files(svc, tmp_path):
    from backend.market.history import infer_symbol
    known = {r["symbol"] for r in svc.history.instruments()}
    assert infer_symbol("Quote-Equity-TCS-EQ-01-12-2021-to-01-12-2026.csv", known) == "TCS"
    assert infer_symbol("NIFTY 50_Historical_PR_01122021to01122026.csv", known) == "NIFTY50"
    assert infer_symbol("532540.csv", known) == "TCS"
    assert infer_symbol("infy_5y.csv", known) == "INFY"
    assert infer_symbol("random.csv", known) is None
    d = tmp_path / "imports"
    d.mkdir()
    bars = X.random_walk(60)
    nse = "Date ,series ,OPEN ,HIGH ,LOW ,PREV. CLOSE ,ltp ,close ,vwap ,52W H ,52W L ,VOLUME ,VALUE ,No of trades \n" + "\n".join(
        f"{__import__('datetime').date.fromisoformat(b['d']).strftime('%d-%b-%Y')},EQ,{b['open']:.2f},{b['high']:.2f},{b['low']:.2f},1,1,"
        f"{b['close']:.2f},1,1,1,\"{b['volume']:,}\",1,1" for b in reversed(bars))
    (d / "Quote-Equity-TCS-EQ-01-12-2021-to-01-12-2026.csv").write_text(nse, encoding="utf-8")
    bse = "Date,Open Price,High Price,Low Price,Close Price,WAP,No.of Shares\n" + "\n".join(
        f"{__import__('datetime').date.fromisoformat(b['d']).strftime('%d-%B-%Y')},{b['open']:.2f},{b['high']:.2f},{b['low']:.2f},{b['close']:.2f},1,{b['volume']}" for b in bars)
    (d / "500325.csv").write_text(bse, encoding="utf-8")
    (d / "mystery.csv").write_text("Date,Close\n2026-01-01,1\n", encoding="utf-8")
    svc.imports_dir = d
    r = svc.import_folder()
    st = {f["file"]: f for f in r["files"]}
    assert st["500325.csv"]["symbol"] == "RELIANCE" and st["500325.csv"]["rows"] == 60
    assert st["Quote-Equity-TCS-EQ-01-12-2021-to-01-12-2026.csv"]["rows"] == 60
    assert st["mystery.csv"]["status"] == "skipped"
    assert svc.history.bars("TCS")[0]["d"] < svc.history.bars("TCS")[-1]["d"] and svc.history.bars("TCS")[-1]["volume"] == bars[-1]["volume"]
    again = svc.import_folder()
    assert again["imported"] == 0 and {f["status"] for f in again["files"]} == {"already imported", "skipped"}
