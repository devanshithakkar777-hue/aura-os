# AURA Market & World Intelligence

Requested by Devanshi on 2026-12-09. Code: `backend/market/`, API: `/api/v1/market/*`, mission tools:
`market.gather` and `market.audit`, tests: `tests/market/`.

It is a research and decision-support system. It does not trade or connect to a broker, and it never sends
an order. It also never invents a news item, a source or a number: if something isn't in a stored source
or computed from stored data, the answer says it is unknown.

## How it fits into AURA

```
News feeds (RSS, GDELT) ─► NewsEngine ─► stories ─► Evidence & Source layer (scope "market")
Price CSV / providers   ─► History (versioned datasets) ─► stats, analogues, fundamentals
                                   │
            Graph (companies, sectors, drivers, countries) ─► ImpactAnalyzer (event -> companies)
                                   │
            Backtest (walk-forward) ─► Forecast ─► Ledger (append-only, hash-chained) ─► Eval dashboard
                                   │
            Screens, briefings, company report (14 analyst roles + synthesis), "why did X move"
                                   │
            market.gather ─► draft (may only use findings) ─► market.audit ─► DELIVERABLE.md
```

* **Storage.** Market data goes in its own SQLite file, `profiles/<id>/database/market.db`, so the core schema stays untouched.
  Sources and verification verdicts are also written to the shared Evidence layer.
* **Consent.** Domain `market`. Export covers follows, custom feeds, your own graph edges, the ledger and evidence.
  Delete removes follows, custom feeds and your edges. The ledger is kept because it is append-only and holds no personal data.
* **Evals.** Provider `market_forecast` reports Brier score, ECE, directional accuracy and coverage of the 90% range from resolved forecasts.
* **Background refresh** is off by default. Turn it on with `PUT /market/settings {"minutes": 60}`. When on, it refreshes news
  and resolves forecasts that are due. It never fetches prices and never downloads anything large.

## Data sources (free and properly licensed by default)

| Source | What | Terms |
|---|---|---|
| RBI, SEBI, NSE, Fed, SEC and ECB RSS | Official announcements | Public feeds published for reading |
| BBC, Economic Times, Mint, Business Standard, BusinessLine and Moneycontrol RSS | News headlines | Publisher RSS for reading. AURA keeps only the headline, link, time and the feed's own description, never full articles |
| GDELT DOC 2.0 | Global news discovery | Free for any use, must credit the GDELT Project (shown in briefings) |
| CSV import (default for prices) | Any market, including NSE and BSE downloads from the exchange websites, and delisted stocks | Your own licensed file |
| Stooq | Daily prices, mostly US and global | A free key has been required since 2026. Personal use |
| Twelve Data | Daily prices | Free Basic plan: US only, 800 requests a day, internal personal use |
| World Bank | Macro indicators | CC BY 4.0, no key |

Yahoo Finance is deliberately left out because its terms don't allow this use. There is no licensed free automated source
for NSE or BSE prices, so choosing one is a decision for Devanshi (see the open questions at the end).

## Importing prices (Devanshi's choice: CSV)

1. Download historical prices from nseindia.com (Get Quote, Historical data) or bseindia.com (Archives), or download an index from NSE Indices.
2. Put the CSV files in the import folder. `GET /market/import-folder` shows where it is: `<AURA data>\profiles\default\market_imports`.
3. Run `POST /market/import-folder`.

AURA recognises:
- NSE quote files: `Quote-Equity-TCS-EQ-...csv`
- NSE index files: `NIFTY 50_Historical_PR_...csv`
- BSE scrip-code files for the seeded companies: `500325.csv`
- Files named `SYMBOL.csv`

A file that has already been imported is skipped. If a newer file changes past prices, the old values are kept as revisions.

## Verification rules

A story's status is one of:
- `verified_official`: an official source published it.
- `corroborated`: at least two independent owners report it. Outlets with the same owner count once: Mint and Hindustan Times
  (HT Media), Economic Times and Times of India, Moneycontrol and CNBC-TV18 (Network18, Reliance group).
- `single_source`, `rumour` (unnamed sources, "in talks") or `opinion`.
- `conflicting`: tone or reported figures disagree between independent outlets.

`POST /market/news/{id}/verify` opens the original pages and records whether each was reachable, paywalled
(recorded, never bypassed) and its own publication date. A mismatch with the feed's date is flagged.

News text is always treated as data. Agents see it marked as untrusted, and nothing in an article can trigger a tool.

## Forecasting rules

* Baselines are random walk and climatology. The learned models are logistic regression, ridge regression and their ensemble.
  Gradient boosting, LSTM and TFT can be added behind the same interface, but they stay only if walk-forward results show
  they beat these.
* Walk-forward testing is purged: a training row is used only once its target is known. One time-ordered split picks the
  model and a later split reports its results.
* "Skill earned" needs the block-bootstrap 95% interval of the Brier improvement over climatology to stay above zero,
  with at least 100 test predictions. Otherwise the forecast is labelled **unvalidated estimate**.
* The strategy check is long or flat only, with 10 bps of costs plus 5 bps of slippage per side, compared with buy and hold.
* Every forecast goes into the ledger before its outcome is known. SQLite triggers refuse edits and deletions, and the hash
  chain (`GET /market/ledger/verify`) detects tampering.
* Horizons are 1d, 5d, 1m, 3m, 6m and 12m. Intraday is refused because no reliable licensed intraday source is connected.

## Answering her example questions

| Question | Route |
|---|---|
| What happened in the world today that could affect the Indian stock market? | `world_today`: verified stories, then impact on Indian companies |
| Which companies could benefit from the latest AI developments? | `beneficiaries`: driver to sector edges, plus recent verified stories |
| Find stocks showing patterns similar to previous major market rallies | `rally_patterns`, with historical lift disclosed |
| Analyse the last five years of this company's performance alongside relevant news | `company_analysis`: 14 roles plus synthesis |
| What sectors could see growth over the next six months? | `sector_outlook`: descriptive, and says it is not a validated forecast |
| Why did this stock rise today? | `why_moved`: market versus stock-specific move, volume, then dated news with its verification |
| Which companies have improving fundamentals but haven't yet seen corresponding price movement? | `fundamentals_lag`: point-in-time fundamentals |

## Windows verification (run on the laptop; the cloud sandbox can't reach news or market hosts)

| # | Check | Pass when |
|---|---|---|
| MI1 | `POST /api/v1/market/news/refresh` | Most built-in feeds report `ok`. Write down any that fail, with their status, so the URL can be fixed |
| MI2 | `GET /api/v1/market/news?since_hours=24` | Stories have real links that open in a browser, and the status labels look right |
| MI3 | `POST /api/v1/market/news/{id}/verify` on a corroborated story | Original pages are opened; paywalled ones show `not_accessible` |
| MI4 | Import a NIFTY 50 CSV and a stock CSV from the NSE website, then `GET /market/companies/{symbol}/why` | Market versus stock move is shown, with news only from the stored feeds |
| MI5 | `POST /market/backtests {"symbol":..., "horizon":"1m"}` with 5+ years of data | Finishes in under a minute; the verdict is honest |
| MI6 | Start a mission: "What happened in the world today that could affect the Indian stock market?" | The deliverable cites only [F#] findings, lists sources and passes the audit |
| MI7 | Open Market Intelligence, press Refresh news, then open a story and press Verify sources and Market impact; import CSVs from Market Command Centre; run Backtest and Forecast for one stock | Each view shows real stored data; failing feeds are listed by name; no console errors |

## Known limits

* The Market Intelligence screen (nav rail) has the seven views: Global Intelligence (globe of where today's stories are, briefing), News Observatory (stories, sources, verify, market impact, follows, source health), Market Command Centre (watchlist, sector moves, CSV import, opportunity leads), Predictive Analytics Lab (backtest, forecast with range cone, ledger, track record), Company Intelligence (analyst findings, five-year chart, why it moved), Research Workbench (audited market missions, sector evidence) and Risk Observatory. The globe is still in reduced-effects mode. A per-screen soundscape and deeper 3D worlds are left to the immersive 3D track.
* No event calendar (results dates, policy meetings) and no institutional ownership data.
* `market.db` is not yet covered by database encryption or backups. The ledger can be exported through consent export.
* Chat doesn't route market questions automatically yet. `backend.market.mission.classify()` and `quick_answer()` are
  ready for the intent router.

## Open questions for Devanshi

1. ~~Automated prices for NSE and BSE~~ Decided 2026-12-12: CSV import from NSE and BSE downloads.
2. Stooq or Twelve Data keys for US prices (free sign-up): only if wanted.
