"""Market data providers behind one interface, so a vendor can be swapped without touching analysis.

Nothing here is assumed free because it is reachable. Each provider states its licence terms,
whether it needs a key (entered by the user in AURA, stored in Windows Credential Manager) and
what it covers. Default is CSV import, which works for any market including NSE/BSE: download
historical prices from the exchange's own website for personal use and import the file.

Bars are daily: date, open, high, low, close, volume. `close` is the provider's adjusted close
when it offers one (splits/dividends), otherwise the raw close; the dataset note records which."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote

from backend.market.net import Fetch, describe, get_with_retry


@dataclass
class Bar:
    d: str
    open: float | None
    high: float | None
    low: float | None
    close: float
    volume: float | None


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    name: str
    needs_key: bool
    licence: str
    coverage: str

    def daily(self, symbol: str, exchange: str, key: str | None) -> tuple[list[Bar], str]: ...


_DATE_KEYS = ("date", "datetime", "timestamp", "day")
_CLOSE_KEYS = ("adj close", "adj_close", "adjusted close", "adjclose", "close price", "close", "ltp", "last")


def _f(v: str | None) -> float | None:
    if v is None:
        return None
    v = v.replace(",", "").strip()
    if v in ("", "-", "null", "None", "NaN"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _date(v: str) -> str | None:
    from datetime import datetime
    v = v.strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%d-%B-%Y", "%d %B %Y", "%d-%b-%y"):
        try:
            return datetime.strptime(v, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_csv(text: str) -> tuple[list[Bar], str]:
    """Flexible CSV: Yahoo/Stooq/NSE/BSE/Investing-style headers. Returns bars sorted by date."""
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ProviderError("CSV has no header row")
    cols = {c.strip().lower().replace("﻿", ""): c for c in reader.fieldnames if c}
    dcol = next((cols[k] for k in _DATE_KEYS if k in cols), None)
    ccol_key = next((k for k in _CLOSE_KEYS if k in cols), None)
    if not dcol or not ccol_key:
        raise ProviderError("CSV needs a Date column and a Close column (got: " + ", ".join(reader.fieldnames) + ")")
    ccol = cols[ccol_key]
    pick = lambda *names: next((cols[n] for n in names if n in cols), None)  # noqa: E731
    o, h, lo = pick("open", "open price"), pick("high", "high price"), pick("low", "low price")
    v = pick("volume", "vol", "vol.", "total traded quantity", "shares traded", "no. of shares")
    bars: dict[str, Bar] = {}
    for r in reader:
        d = _date(r.get(dcol) or "")
        c = _f(r.get(ccol))
        if not d or c is None or c <= 0:
            continue
        bars[d] = Bar(d, _f(r.get(o)) if o else None, _f(r.get(h)) if h else None, _f(r.get(lo)) if lo else None, c,
                      _f(r.get(v)) if v else None)
    if not bars:
        raise ProviderError("CSV contained no usable rows")
    note = "adjusted close" if "adj" in ccol_key else "close as provided (check it is split-adjusted)"
    return [bars[k] for k in sorted(bars)], note


class CsvImport:
    name = "csv"
    needs_key = False
    licence = "Your own file. Use data you are licensed to use (e.g. exchange website downloads for personal use)."
    coverage = "Any market, any instrument you have a file for (NSE, BSE, indices, delisted stocks)."

    def daily(self, symbol, exchange, key):  # pragma: no cover - import goes through parse_csv
        raise ProviderError("CSV is imported, not fetched: use the import action with the file contents")


class Stooq:
    name = "stooq"
    needs_key = True
    licence = ("Free API key from stooq.com (required since 2026). Terms are Stooq's; treat as personal, "
               "non-commercial use.")
    coverage = "US and many global stocks and indices; NSE/BSE coverage is limited."
    INDEX = {"SPX": "^spx", "NIFTY50": "^nsei"}

    def map(self, symbol: str, exchange: str) -> str:
        if symbol in self.INDEX:
            return self.INDEX[symbol]
        return f"{symbol.lower()}.us" if exchange in ("NASDAQ", "NYSE") else symbol.lower()

    def __init__(self, fetch: Fetch) -> None:
        self.fetch = fetch

    def daily(self, symbol, exchange, key):
        if not key:
            raise ProviderError("Stooq needs an API key: add it in Market settings")
        code, body = get_with_retry(self.fetch, f"https://stooq.com/q/d/l/?s={quote(self.map(symbol, exchange))}&i=d&apikey={quote(key)}")
        if code != 200:
            raise ProviderError("Stooq: " + describe(code, body))
        if body.lstrip().startswith("<") or "No data" in body[:50]:
            raise ProviderError("Stooq returned no data for this symbol (or the key was refused)")
        return parse_csv(body)


class TwelveData:
    name = "twelvedata"
    needs_key = True
    licence = ("Free Basic key from twelvedata.com: 800 requests/day, internal personal use only, not licensed "
               "for commercial display.")
    coverage = "Free plan: US equities and ETFs, forex, crypto. Indian exchanges need a paid plan (check before relying on it)."

    def __init__(self, fetch: Fetch) -> None:
        self.fetch = fetch

    def daily(self, symbol, exchange, key):
        if not key:
            raise ProviderError("Twelve Data needs an API key: add it in Market settings")
        url = (f"https://api.twelvedata.com/time_series?symbol={quote(symbol)}&exchange={quote(exchange)}&interval=1day"
               f"&outputsize=5000&format=JSON&apikey={quote(key)}")
        code, body = get_with_retry(self.fetch, url)
        if code != 200:
            raise ProviderError("Twelve Data: " + describe(code, body))
        data = json.loads(body)
        if data.get("status") == "error":
            raise ProviderError("Twelve Data: " + str(data.get("message", "error"))[:200])
        bars = []
        for v in data.get("values") or []:
            c = _f(v.get("close"))
            d = _date(v.get("datetime", "")[:10])
            if d and c:
                bars.append(Bar(d, _f(v.get("open")), _f(v.get("high")), _f(v.get("low")), c, _f(v.get("volume"))))
        if not bars:
            raise ProviderError("Twelve Data returned no rows")
        return sorted(bars, key=lambda b: b.d), "close as provided (Twelve Data daily; not dividend-adjusted)"


def registry(fetch: Fetch) -> dict[str, object]:
    return {"csv": CsvImport(), "stooq": Stooq(fetch), "twelvedata": TwelveData(fetch)}


# ---- Macro indicators: World Bank (open data, CC BY 4.0, no key) ---------------------------------
WORLD_BANK_CREDIT = "World Bank Open Data (CC BY 4.0), https://data.worldbank.org/"
WB_INDICATORS = {
    "gdp_growth": ("NY.GDP.MKTP.KD.ZG", "GDP growth, annual %"),
    "inflation_cpi": ("FP.CPI.TOTL.ZG", "Inflation, consumer prices, annual %"),
    "unemployment": ("SL.UEM.TOTL.ZS", "Unemployment, % of labour force (ILO estimate)"),
    "current_account": ("BN.CAB.XOKA.GD.ZS", "Current account balance, % of GDP"),
    "real_interest_rate": ("FR.INR.RINR", "Real interest rate, %"),
}


def world_bank(fetch: Fetch, country: str, indicator: str) -> dict:
    if indicator not in WB_INDICATORS:
        raise ValueError("unknown indicator; choose " + ", ".join(WB_INDICATORS))
    code_, label = WB_INDICATORS[indicator]
    url = f"https://api.worldbank.org/v2/country/{quote(country)}/indicator/{code_}?format=json&per_page=80"
    code, body = get_with_retry(fetch, url)
    if code != 200:
        raise ProviderError("World Bank: " + describe(code, body))
    data = json.loads(body)
    if not isinstance(data, list) or len(data) < 2 or not data[1]:
        raise ProviderError("World Bank returned no data")
    points = sorted(({"year": int(r["date"]), "value": r["value"]} for r in data[1] if r.get("value") is not None),
                    key=lambda p: p["year"])
    return {"country": country, "indicator": indicator, "label": label, "points": points, "source": url, "credit": WORLD_BANK_CREDIT}
