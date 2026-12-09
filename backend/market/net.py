"""Outbound HTTP for market and news sources.

Only the request URL leaves the computer: no name, email or key unless a provider needs a key the
user entered. Generic User-Agent. Public hosts only (private/LAN addresses are refused). Responses
are size-capped. Paywalls and access controls are respected: a 401/402/403 is recorded as
"not accessible", never worked around."""
from __future__ import annotations

import ipaddress
import socket
import time
import urllib.error
import urllib.request
from typing import Callable
from urllib.parse import urlparse

UA = "AURA-market/1.0 (personal research assistant)"
MAX_BYTES = 4_000_000
Fetch = Callable[[str], tuple[int, str]]
SLEEP = time.sleep  # tests replace this
RETRY = {0, 429, 500, 502, 503, 504}


class NetError(RuntimeError):
    pass


def check_public(url: str) -> None:
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname:
        raise NetError("only https addresses are allowed")
    if u.username or u.password:
        raise NetError("addresses with credentials are not allowed")
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except socket.gaierror as exc:
        raise NetError(f"could not resolve {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise NetError("private, local and reserved network addresses are blocked")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_NoRedirect)


def http_get(url: str, timeout: float = 20.0) -> tuple[int, str]:
    """(status, body). status 0 = connection error / timeout (body holds the reason)."""
    try:
        check_public(url)
    except NetError as exc:
        return 0, str(exc)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with _opener.open(req, timeout=timeout) as r:  # noqa: S310 (https, public host checked)
            data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return 0, "response too large"
            charset = r.headers.get_content_charset() or "utf-8"
            return r.status, data.decode(charset, "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (OSError, ValueError, NetError) as exc:
        return 0, str(exc)


def get_with_retry(fetch: Fetch, url: str, retries: int = 2) -> tuple[int, str]:
    code, body = fetch(url)
    for attempt in range(retries):
        if code not in RETRY:
            break
        SLEEP(2 ** attempt * (2.0 if code == 429 else 1.0))
        code, body = fetch(url)
    return code, body


def describe(code: int, body: str = "") -> str:
    if code == 200:
        return "ok"
    if code in (401, 402, 403):
        return f"not accessible ({code}): login, paywall or access restriction, not bypassed"
    if code == 404:
        return "not found (404)"
    if code == 429:
        return "rate limited (429)"
    if code == 0:
        return f"no connection: {body[:120]}"
    return f"error {code}"
