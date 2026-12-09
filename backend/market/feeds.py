"""News sources: a registry of feeds (RSS/Atom and the GDELT DOC API) and their parsers.

Default sources are free and published for reading: official RSS feeds of regulators and central
banks, RSS feeds of established outlets, and GDELT (free; credit "GDELT Project",
https://www.gdeltproject.org/). AURA stores the headline, link, publication time and the feed's own
short description, never full article text. Endpoints are checked on first fetch; a feed that stops
answering shows its error in the feed list instead of silently returning nothing.

tier: official (government, regulator, central bank, exchange) | established (newsroom with
editorial standards) | aggregator (index of other outlets) | other."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

GDELT_CREDIT = "News discovery by the GDELT Project (https://www.gdeltproject.org/)"

# id, name, url, kind, owner, tier, region, topics
DEFAULT_FEEDS: list[tuple] = [
    ("rbi_press", "Reserve Bank of India: press releases", "https://www.rbi.org.in/pressreleases_rss.xml", "rss", "Reserve Bank of India", "official", "IN", ["central_banks", "banking_markets"]),
    ("sebi", "SEBI: news and orders", "https://www.sebi.gov.in/sebirss.xml", "rss", "Securities and Exchange Board of India", "official", "IN", ["policy_regulation", "banking_markets"]),
    ("nse_announce", "NSE: corporate announcements", "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml", "rss", "National Stock Exchange of India", "official", "IN", ["corporate"]),
    ("fed_press", "US Federal Reserve: press releases", "https://www.federalreserve.gov/feeds/press_all.xml", "rss", "US Federal Reserve", "official", "US", ["central_banks", "macro"]),
    ("sec_press", "US SEC: press releases", "https://www.sec.gov/news/pressreleases.rss", "rss", "US Securities and Exchange Commission", "official", "US", ["policy_regulation"]),
    ("ecb_press", "European Central Bank: press", "https://www.ecb.europa.eu/rss/press.html", "rss", "European Central Bank", "official", "EU", ["central_banks", "macro"]),
    ("bbc_business", "BBC News: business", "https://feeds.bbci.co.uk/news/business/rss.xml", "rss", "BBC", "established", "global", ["corporate", "macro"]),
    ("bbc_world", "BBC News: world", "https://feeds.bbci.co.uk/news/world/rss.xml", "rss", "BBC", "established", "global", ["geopolitics"]),
    ("bbc_tech", "BBC News: technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "rss", "BBC", "established", "global", ["technology_ai"]),
    ("et_markets", "The Economic Times: markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "rss", "Times Group (Bennett, Coleman & Co)", "established", "IN", ["banking_markets", "corporate"]),
    ("mint_markets", "Mint: markets", "https://www.livemint.com/rss/markets", "rss", "HT Media", "established", "IN", ["banking_markets", "corporate"]),
    ("bs_markets", "Business Standard: markets", "https://www.business-standard.com/rss/markets-106.rss", "rss", "Business Standard Pvt Ltd", "established", "IN", ["banking_markets", "corporate"]),
    ("hbl_markets", "BusinessLine: markets", "https://www.thehindubusinessline.com/markets/feeder/default.rss", "rss", "The Hindu Group", "established", "IN", ["banking_markets", "corporate"]),
    ("moneycontrol", "Moneycontrol: latest news", "https://www.moneycontrol.com/rss/latestnews.xml", "rss", "Network18 (Reliance Industries group)", "established", "IN", ["banking_markets", "corporate"]),
    ("gdelt_india_markets", "GDELT: India economy and markets", "gdelt:(sensex OR nifty OR RBI OR \"Indian economy\" OR \"Indian stocks\")", "gdelt", "GDELT Project (aggregator)", "aggregator", "IN", ["banking_markets", "macro"]),
    ("gdelt_world_econ", "GDELT: global economy", "gdelt:(\"central bank\" OR inflation OR tariffs OR \"oil prices\" OR semiconductor)", "gdelt", "GDELT Project (aggregator)", "aggregator", "global", ["macro", "trade"]),
]

LICENCE = {
    "rss": "Publisher RSS feed for reading; AURA keeps headline, link, time and the feed's description only.",
    "gdelt": GDELT_CREDIT + ". Free for any use with credit; links point to the original publishers.",
}

TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_|ref$|refsrc$|cmpid$|ocid$|from$|src$)")


@dataclass
class RawItem:
    url: str
    title: str
    summary: str = ""
    published_at: str | None = None
    source_name: str = ""
    domain: str = ""
    lang: str | None = None
    country: str | None = None
    extra: dict = field(default_factory=dict)


def canonical_url(url: str) -> str:
    u = urlparse(url.strip())
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=False) if not TRACKING.match(k.lower())]
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.").removeprefix("amp.")
    path = re.sub(r"/amp/?$|/+$", "", u.path) or "/"
    return urlunparse(("https" if u.scheme in ("http", "https") else u.scheme, host, path, "", urlencode(q), ""))


def domain_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _text(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_date(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip()
    try:
        return _iso(parsedate_to_datetime(s))
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y%m%dT%H%M%SZ", "%Y-%m-%d"):
        try:
            return _iso(datetime.strptime(s.replace("Z", "+0000") if "%z" in fmt else s, fmt))
        except ValueError:
            continue
    try:
        return _iso(datetime.fromisoformat(s))
    except ValueError:
        return None


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_feed(xml: str, source_name: str = "") -> list[RawItem]:
    """RSS 2.0, RSS 1.0 (RDF) and Atom. Raises ValueError on unparseable input."""
    if "<!ENTITY" in xml[:4000]:
        raise ValueError("feed declares XML entities; refused")
    try:
        root = ET.fromstring(xml.encode("utf-8") if isinstance(xml, str) else xml)
    except ET.ParseError as exc:
        raise ValueError(f"not a valid RSS/Atom feed: {exc}") from exc
    items: list[RawItem] = []
    for el in root.iter():
        tag = _strip_ns(el.tag)
        if tag not in ("item", "entry"):
            continue
        f: dict[str, str] = {}
        link = ""
        for ch in el:
            t = _strip_ns(ch.tag)
            if t == "link":
                href = ch.attrib.get("href")
                if href and ch.attrib.get("rel", "alternate") == "alternate":
                    link = link or href
                elif (ch.text or "").strip():
                    link = link or ch.text.strip()
            elif t in ("title", "description", "summary", "content", "pubDate", "published", "updated", "date", "guid"):
                f.setdefault(t, (ch.text or "") if t != "content" else "".join(ch.itertext()))
        if not link and f.get("guid", "").startswith("http"):
            link = f["guid"].strip()
        title = _text(f.get("title"))
        if not link or not title:
            continue
        summary = _text(f.get("description") or f.get("summary") or f.get("content"))[:600]
        pub = parse_date(f.get("pubDate") or f.get("published") or f.get("date") or f.get("updated"))
        items.append(RawItem(url=link, title=title, summary=summary, published_at=pub,
                             source_name=source_name, domain=domain_of(link)))
    return items


def gdelt_url(query: str, timespan: str = "1d", maxrecords: int = 75) -> str:
    return ("https://api.gdeltproject.org/api/v2/doc/doc?query=" + quote(query) +
            f"&mode=artlist&format=json&sort=datedesc&maxrecords={int(maxrecords)}&timespan={quote(timespan)}")


def parse_gdelt(payload: dict) -> list[RawItem]:
    out: list[RawItem] = []
    for a in payload.get("articles") or []:
        url, title = a.get("url"), _text(a.get("title"))
        if not url or not title:
            continue
        out.append(RawItem(url=url, title=title, published_at=parse_date(a.get("seendate")),
                           source_name=a.get("domain") or domain_of(url), domain=(a.get("domain") or domain_of(url)).lower(),
                           lang=a.get("language"), country=a.get("sourcecountry"), extra={"via": "gdelt"}))
    return out


# Publisher ownership by domain, used to count *independent* corroboration (two outlets owned by the
# same group are one source). Unknown domains count as their own owner.
DOMAIN_OWNERS = {
    "economictimes.indiatimes.com": "Times Group (Bennett, Coleman & Co)", "timesofindia.indiatimes.com": "Times Group (Bennett, Coleman & Co)",
    "livemint.com": "HT Media", "hindustantimes.com": "HT Media", "business-standard.com": "Business Standard Pvt Ltd",
    "thehindubusinessline.com": "The Hindu Group", "thehindu.com": "The Hindu Group",
    "moneycontrol.com": "Network18 (Reliance Industries group)", "news18.com": "Network18 (Reliance Industries group)",
    "cnbctv18.com": "Network18 (Reliance Industries group)", "firstpost.com": "Network18 (Reliance Industries group)",
    "ndtv.com": "NDTV (Adani group)", "ndtvprofit.com": "NDTV (Adani group)", "indianexpress.com": "Indian Express Group",
    "financialexpress.com": "Indian Express Group", "bbc.co.uk": "BBC", "bbc.com": "BBC", "reuters.com": "Thomson Reuters",
    "bloomberg.com": "Bloomberg", "ft.com": "Nikkei (Financial Times)", "wsj.com": "News Corp", "cnbc.com": "Comcast (NBCUniversal)",
    "apnews.com": "Associated Press", "theguardian.com": "Guardian Media Group", "nytimes.com": "New York Times Co",
    "rbi.org.in": "Reserve Bank of India", "sebi.gov.in": "Securities and Exchange Board of India", "pib.gov.in": "Government of India (PIB)",
    "nseindia.com": "National Stock Exchange of India", "bseindia.com": "BSE Ltd", "federalreserve.gov": "US Federal Reserve",
    "sec.gov": "US Securities and Exchange Commission", "ecb.europa.eu": "European Central Bank",
}
OFFICIAL_SUFFIXES = (".gov", ".gov.in", ".nic.in", ".gov.uk", ".europa.eu", "rbi.org.in", "sebi.gov.in", "nseindia.com",
                     "bseindia.com", "federalreserve.gov", "imf.org", "worldbank.org")
ESTABLISHED = {"Times Group (Bennett, Coleman & Co)", "HT Media", "Business Standard Pvt Ltd", "The Hindu Group",
               "Network18 (Reliance Industries group)", "NDTV (Adani group)", "Indian Express Group", "BBC", "Thomson Reuters",
               "Bloomberg", "Nikkei (Financial Times)", "News Corp", "Comcast (NBCUniversal)", "Associated Press",
               "Guardian Media Group", "New York Times Co"}


def owner_and_tier(domain: str) -> tuple[str, str]:
    d = domain.lower().removeprefix("www.")
    parts = d.split(".")
    owner = None
    for i in range(len(parts) - 1):
        owner = DOMAIN_OWNERS.get(".".join(parts[i:]))
        if owner:
            break
    if any(d == s.lstrip(".") or d.endswith(s if s.startswith(".") else "." + s) or d == s for s in OFFICIAL_SUFFIXES):
        return owner or d, "official"
    if owner in ESTABLISHED:
        return owner, "established"
    return owner or d, "other"
