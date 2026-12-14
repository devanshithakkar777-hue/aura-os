"""Market & World Intelligence API (/api/v1/market/...). Research and decision support only:
there is no endpoint that trades, connects a broker or sends anything outside the computer
except read-only requests to the enabled news and data sources."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.market.features import HORIZONS
from backend.market.providers import ProviderError

router = APIRouter(prefix="/market", tags=["market"])


def m(request: Request):
    svc = getattr(request.app.state.container, "market", None)
    if svc is None:
        raise HTTPException(503, "market intelligence is not available")
    return svc


def guard(fn):
    try:
        return fn()
    except ProviderError as exc:
        raise HTTPException(424, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404 if "not found" in str(exc) else 400, str(exc)) from exc


def horizon(h: str) -> int:
    if h in HORIZONS:
        return HORIZONS[h]
    if h == "intraday":
        raise HTTPException(400, "intraday forecasts are not offered: no reliable licensed intraday data source is connected")
    raise HTTPException(400, "horizon must be one of " + ", ".join(HORIZONS))


# ---- news ----------------------------------------------------------------------------------------
class FeedIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=1000)
    tier: str = Field("auto", pattern="^(auto|official|established|aggregator|other)$")
    region: str = Field("global", max_length=20)
    topics: list[str] = []


class Toggle(BaseModel):
    enabled: bool


class FollowIn(BaseModel):
    kind: str
    value: str = Field(min_length=1, max_length=120)


class RefreshIn(BaseModel):
    feed_ids: list[str] | None = None
    timespan: str = Field("1d", pattern=r"^\d{1,3}(min|h|d|w)$")


@router.get("/feeds")
def feeds(request: Request):
    return m(request).news.feeds()


@router.post("/feeds", status_code=201)
def add_feed(body: FeedIn, request: Request):
    return guard(lambda: m(request).news.add_feed(body.name, body.url, body.tier, body.region, body.topics))


@router.post("/feeds/{fid}/enabled")
def toggle_feed(fid: str, body: Toggle, request: Request):
    return guard(lambda: m(request).news.set_enabled(fid, body.enabled))


@router.delete("/feeds/{fid}", status_code=204)
def delete_feed(fid: str, request: Request):
    guard(lambda: m(request).news.remove_feed(fid))


@router.post("/news/refresh")
def refresh(body: RefreshIn, request: Request):
    return m(request).news.refresh(body.feed_ids, body.timespan)


@router.get("/news")
def stories(request: Request, topic: str | None = None, region: str | None = None, entity: str | None = None,
            status: str | None = None, q: str | None = None, since_hours: int | None = 72, min_relevance: float = 0, limit: int = 50):
    return m(request).news.stories(topic, region, entity, status, q, since_hours, min_relevance, min(limit, 200))


@router.get("/news/{story_id}")
def story(story_id: str, request: Request):
    return guard(lambda: m(request).news.story(story_id))


@router.post("/news/{story_id}/verify")
def verify(story_id: str, request: Request):
    return guard(lambda: m(request).news.verify_story(story_id))


@router.get("/news/{story_id}/impact")
def impact(story_id: str, request: Request):
    return guard(lambda: m(request).story_impact(story_id))


@router.get("/follows")
def follows(request: Request):
    return m(request).news.follows()


@router.post("/follows", status_code=201)
def follow(body: FollowIn, request: Request):
    return guard(lambda: m(request).news.follow(body.kind, body.value))


@router.delete("/follows/{fid}", status_code=204)
def unfollow(fid: str, request: Request):
    guard(lambda: m(request).news.unfollow(fid))


# ---- market data ---------------------------------------------------------------------------------
class InstrumentIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    exchange: str = Field(min_length=2, max_length=20)
    country: str = Field(min_length=2, max_length=2)
    currency: str = Field(min_length=3, max_length=3)
    sector: str = ""
    industry: str = ""
    aliases: list[str] = []
    benchmark: str = ""
    delisted_on: str | None = None


class CsvIn(BaseModel):
    csv: str = Field(min_length=10, max_length=20_000_000)
    source: str = Field("csv", max_length=60)


class FetchIn(BaseModel):
    provider: str


class KeyIn(BaseModel):
    key: str = Field(min_length=4, max_length=200)


@router.get("/providers")
def providers(request: Request):
    return m(request).provider_status()


@router.put("/providers/{name}/key", status_code=204)
def set_key(name: str, body: KeyIn, request: Request):
    guard(lambda: m(request).set_key(name, body.key))


@router.get("/instruments")
def instruments(request: Request):
    return m(request).history.instruments()


@router.post("/instruments", status_code=201)
def add_instrument(body: InstrumentIn, request: Request):
    return guard(lambda: m(request).history.add_instrument(**body.model_dump()))


@router.post("/instruments/{symbol}/import")
def import_csv(symbol: str, body: CsvIn, request: Request):
    return guard(lambda: m(request).history.import_csv(symbol, body.csv, body.source))


@router.post("/instruments/{symbol}/fetch")
def fetch_prices(symbol: str, body: FetchIn, request: Request):
    return guard(lambda: m(request).fetch_prices(symbol, body.provider))


@router.get("/import-folder")
def import_folder_info(request: Request):
    svc = m(request)
    svc.imports_dir.mkdir(parents=True, exist_ok=True)
    return {"folder": str(svc.imports_dir), "csv_files": sorted(p.name for p in svc.imports_dir.glob("*.csv")),
            "how": "Download historical prices from nseindia.com or bseindia.com, put the CSV files here, then import."}


@router.post("/import-folder")
def import_folder(request: Request):
    return m(request).import_folder()


@router.post("/fundamentals/import")
def import_fund(body: CsvIn, request: Request):
    return guard(lambda: m(request).history.import_fundamentals_csv(body.csv, body.source))


@router.get("/instruments/{symbol}/bars")
def bars(symbol: str, request: Request, start: str | None = None, end: str | None = None):
    return guard(lambda: m(request).history.bars(symbol, start, end))


@router.get("/instruments/{symbol}/stats")
def stats(symbol: str, request: Request, start: str | None = None, end: str | None = None):
    return guard(lambda: m(request).history.stats(symbol, start, end))


@router.get("/instruments/{symbol}/compare")
def compare(symbol: str, request: Request, periods: str):
    """periods=2020-01-01..2020-12-31,2024-01-01..2024-12-31"""
    try:
        ps = [tuple(p.split("..", 1)) for p in periods.split(",")]
    except ValueError as exc:
        raise HTTPException(400, "periods must look like 2020-01-01..2020-12-31,2024-01-01..2024-12-31") from exc
    return m(request).history.compare_periods(symbol, ps)  # type: ignore[arg-type]


@router.get("/instruments/{symbol}/analogues")
def analogues(symbol: str, request: Request, window: int = 60, forward: int = 20):
    return m(request).history.analogues(symbol, window, forward)


@router.get("/instruments/{symbol}/fundamentals")
def fundamentals(symbol: str, request: Request):
    return m(request).history.fundamentals(symbol)


@router.get("/instruments/{symbol}/datasets")
def datasets(symbol: str, request: Request):
    svc = m(request)
    return {"datasets": svc.history.datasets(symbol), "revisions": svc.history.revisions(symbol)}


@router.get("/macro/{country}/{indicator}")
def macro(country: str, indicator: str, request: Request):
    return guard(lambda: m(request).macro(country, indicator))


# ---- graph ---------------------------------------------------------------------------------------
class EdgeIn(BaseModel):
    src: str = Field(min_length=1, max_length=80)
    dst: str = Field(min_length=1, max_length=80)
    rel: str
    polarity: float = 0
    note: str = Field("", max_length=500)


@router.get("/graph")
def graph(request: Request, node: str | None = None, depth: int = 2):
    svc = m(request)
    return svc.graph.neighbourhood(node, min(depth, 3)) if node else {"edges": svc.graph.edges()}


@router.post("/graph/edges", status_code=201)
def add_edge(body: EdgeIn, request: Request):
    return guard(lambda: m(request).graph.add_edge(body.src, body.dst, body.rel, body.polarity, body.note))


@router.delete("/graph/edges/{eid}", status_code=204)
def del_edge(eid: str, request: Request):
    guard(lambda: m(request).graph.remove_edge(eid))


# ---- forecasting ---------------------------------------------------------------------------------
class BacktestIn(BaseModel):
    symbol: str
    horizon: str = "1m"
    min_train: int = Field(500, ge=250, le=5000)


class ForecastIn(BaseModel):
    symbol: str
    horizon: str = "1m"


@router.post("/backtests")
def backtest(body: BacktestIn, request: Request):
    return guard(lambda: m(request).backtest(body.symbol, horizon(body.horizon), body.min_train))


@router.get("/backtests")
def backtests(request: Request, symbol: str | None = None):
    return m(request).backtests(symbol)


@router.get("/backtests/{bid}")
def backtest_get(bid: str, request: Request):
    r = m(request).store.one("SELECT * FROM backtests WHERE id=?", (bid,))
    if not r:
        raise HTTPException(404, "backtest not found")
    return r


@router.post("/forecasts")
def forecast(body: ForecastIn, request: Request):
    return guard(lambda: m(request).forecast(body.symbol, horizon(body.horizon)))


@router.get("/ledger")
def ledger(request: Request, symbol: str | None = None, limit: int = 200):
    return m(request).ledger.list(symbol, min(limit, 2000))


@router.post("/ledger/resolve")
def resolve(request: Request):
    return m(request).resolve_forecasts()


@router.get("/ledger/scoreboard")
def scoreboard(request: Request):
    return m(request).ledger.scoreboard()


@router.get("/ledger/verify")
def verify_chain(request: Request):
    return m(request).ledger.verify_chain()


# ---- screens, briefings, analysis ----------------------------------------------------------------
class AutoRefreshIn(BaseModel):
    minutes: int = Field(ge=0, le=1440)


@router.get("/opportunities")
def opportunities(request: Request):
    return m(request).opportunities()


@router.get("/risks")
def risks(request: Request):
    return m(request).risks()


@router.get("/briefing")
def briefing(request: Request, kind: str = "morning", region: str | None = None):
    return m(request).briefing(kind, region)


@router.get("/sectors/outlook")
def sectors(request: Request, months: int = 6):
    return m(request).sector_outlook(months)


@router.get("/rally-screen")
def rally(request: Request):
    return m(request).history.rally_screen()


@router.get("/companies/{symbol}")
def company(symbol: str, request: Request):
    return guard(lambda: m(request).company(symbol))


@router.get("/companies/{symbol}/why")
def why(symbol: str, request: Request, date: str | None = None):
    return guard(lambda: m(request).why(symbol, date))


@router.get("/settings")
def settings(request: Request):
    c = request.app.state.container
    return {"auto_refresh_minutes": c.market_scheduler.minutes() if getattr(c, "market_scheduler", None) else 0}


@router.put("/settings")
def put_settings(body: AutoRefreshIn, request: Request):
    c = request.app.state.container
    return {"auto_refresh_minutes": guard(lambda: c.market_scheduler.set_minutes(body.minutes))}
